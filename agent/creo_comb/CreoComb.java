import com.ptc.cipjava.*;
import com.ptc.pfc.pfcSession.*;
import com.ptc.pfc.pfcModel.*;
import com.ptc.pfc.pfcAsyncConnection.*;
import com.ptc.pfc.pfcModelItem.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;

/**
 * ЧЕСАЛКА (CreoComb) — JLINK, без CREOSON.
 * Причёсывает детали и сборки по ЭТАЛОНУ (шаблон из config.pro): уравнения и параметры.
 * ПРАВИЛО ДОМА: сначала только чтение (scan), запись — отдельным режимом add с бэкапом.
 *
 * Режимы:
 *   tpl-plan [config.pro]        - какие шаблоны прописаны в конфиге и какие файлы реально есть
 *   dump     <папка|файл> [имя]  - показать уравнения и параметры одной модели (Creo)
 *   scan     <папка> [config]    - чего не хватает моделям папки против шаблонов (ТОЛЬКО ЧТЕНИЕ)
 */
public class CreoComb {
  static final String CFG_DEFAULT = "Z:\\PTC\\CREO-START\\START-STD\\config.pro";
  static final String[] TPL_KEYS = {
    "template_solidpart", "template_designasm", "template_sheetmetalpart",
    "template_mfgmold", "template_mfgcast", "template_mfgnc", "template_mold_layout", "template_drawing"
  };
  static int LIMIT = 500;   // предохранитель: сколько моделей максимум трогаем за проход

  /** Режимы, которым нужен живой Creo (все прочие — tpl-plan и help). 02.10.2026:
   *  проверка режима до connect(), иначе «неизвестный режим» выглядел как «нужен Creo». */
  static final java.util.Set<String> MODES_WITH_CREO = new java.util.HashSet<String>(
      java.util.Arrays.asList("refs", "probe-open", "probe-open-f", "add", "mkparam",
                              "typcheck", "roles", "mfgcheck", "typcheck-here", "setparam",
                              "dump", "scan", "scan-here"));

  public static void main(String[] a) {
    try {
      for (int i = 0; i < a.length; i++) a[i] = a[i].replace("\"", "").trim();
      for (int i = 0; i < a.length; i++) if (a[i].equals("--limit") && i + 1 < a.length) LIMIT = Integer.parseInt(a[i + 1]);
      for (int i = 0; i < a.length; i++) if (a[i].equals("--limit") && i + 1 < a.length) LIMIT = Integer.parseInt(a[i + 1]);
      String mode = a.length > 0 ? a[0].toLowerCase() : "help";
      if (mode.equals("help")) { usage(); return; }
      if (mode.equals("tpl-plan")) { tplPlan(a.length > 1 ? a[1] : CFG_DEFAULT); return; }

      // 02.10.2026: неизвестный режим распознавался ПОСЛЕ connect() — и без Creo человек получал
      // «нужен запущенный Creo» вместо «неизвестный режим». Проверяем ДО подключения.
      if (!MODES_WITH_CREO.contains(mode)) {
        System.out.println("НЕИЗВЕСТНЫЙ РЕЖИМ: " + mode);
        usage();
        System.exit(4);
      }

      System.loadLibrary("pfcasyncmt");
      Session s = connect().GetSession();
      System.out.println("cwd сессии = " + s.GetCurrentDirectory());
      if (mode.equals("refs")) { refs(s, a.length > 1 ? a[1] : CFG_DEFAULT); return; }
      if (mode.equals("probe-open")) { probeOpen(s, a.length > 1 ? a[1] : "", a.length > 2 ? a[2] : ""); return; }
      if (mode.equals("probe-open-f")) { probeOpenFile(s, a.length > 1 ? a[1] : ""); return; }
      if (mode.equals("add")) { comb(s, a.length > 1 ? a[1] : "", a.length > 2 && !a[2].startsWith("--") ? a[2] : CFG_DEFAULT, hasFlag(a, "--apply"), hasFlag(a, "--empty-first")); return; }
      if (mode.equals("mkparam")) { mkParam(s, a.length > 1 ? a[1] : "", a.length > 2 ? a[2] : "", a.length > 3 ? a[3] : ""); return; }
      if (mode.equals("typcheck")) { typCheck(s, a.length > 1 ? a[1] : ""); return; }
      if (mode.equals("roles")) { roles(s, a.length > 1 ? a[1] : ""); return; }
      if (mode.equals("mfgcheck")) { mfgCheck(s, a.length > 1 ? a[1] : ""); return; }
      if (mode.equals("typcheck-here")) { typCheck(s, s.GetCurrentDirectory()); return; }
      if (mode.equals("setparam")) { setParam(s, a.length > 1 ? a[1] : "", a.length > 2 ? a[2] : "", a.length > 3 ? a[3] : "", hasFlag(a, "--save")); return; }
      if (mode.equals("dump")) { dump(s, a.length > 1 ? a[1] : "", a.length > 2 ? a[2] : ""); return; }
      if (mode.equals("scan")) { scan(s, a.length > 1 ? a[1] : "", a.length > 2 ? a[2] : CFG_DEFAULT); return; }
      if (mode.equals("scan-here")) { scan(s, s.GetCurrentDirectory(), a.length > 1 ? a[1] : CFG_DEFAULT); return; }
      usage();
      System.exit(4);   // неизвестный режим (02.10.2026): раньше был тихий код 0
    } catch (Throwable t) {
      // 02.10.2026: было `System.out.println + printStackTrace` и ВЫХОД 0 — планировщик
      // и окно считали прогон успешным. Теперь: честный текст без стека + код 2.
      String msg = String.valueOf(t);
      if (msg.indexOf("XToolkitNotFound") >= 0) {
        System.out.println("НУЖЕН ЗАПУЩЕННЫЙ CREO: не найдено активной сессии (XToolkitNotFound).");
        System.out.println("Режимы без Creo: tpl-plan (план шаблонов из config.pro), help.");
        System.exit(2);
      }
      System.out.println("ОШИБКА: " + t);
      System.exit(2);
    }
  }

  /** Открыть модель по ФАЙЛУ (имя может быть с версией .N): тип берём из РАСШИРЕНИЯ,
   *  чтобы не схватить одноимённую модель другого типа (d25.mfg ≠ d25.prt). */
  static Model openAny(Session s, File f) throws Exception {
    String n = f.getName();
    String low = n.toLowerCase();
    String ext = low.matches(".*\\.asm(\\.\\d+)?$") ? "asm"
               : low.matches(".*\\.mfg(\\.\\d+)?$") ? "mfg"
               : low.matches(".*\\.drw(\\.\\d+)?$") ? "drw"
               : low.matches(".*\\.frm(\\.\\d+)?$") ? "frm"
               : low.matches(".*\\.sec(\\.\\d+)?$") ? "sec"
               : low.matches(".*\\.lay(\\.\\d+)?$") ? "lay" : "prt";
    ModelType mt = ext.equals("asm") ? ModelType.MDL_ASSEMBLY
                : ext.equals("mfg") ? ModelType.MDL_MFG
                : ext.equals("drw") ? ModelType.MDL_DRAWING
                : ext.equals("lay") ? ModelType.MDL_LAYOUT
                : ext.equals("sec") ? ModelType.MDL_2D_SECTION : ModelType.MDL_PART;
    String base = n.replaceAll("\\.(prt|asm|mfg|drw|frm|sec|lay)(\\.\\d+)?$", "");
    s.ChangeDirectory(f.getParent());
    Throwable last = null;
    // 1) для .mfg сначала пробуем по имени файла без версии — иначе Creo может взять одноимённую .prt
    try { return s.RetrieveModel(pfcModel.ModelDescriptor_CreateFromFileName(
            new File(f.getParent(), base + "." + ext).getPath())); }
    catch (Throwable t) { last = t; }
    try { return s.RetrieveModel(pfcModel.ModelDescriptor_Create(mt, base, null)); }
    catch (Throwable t) { last = t; }
    try { return s.RetrieveModel(pfcModel.ModelDescriptor_CreateFromFileName(f.getPath())); }
    catch (Throwable t) { last = t; }
    throw new Exception("не открылась " + n + " (" + last + ")");
  }

  /** Подключение к Creo. Если сессий несколько, обычный Connect даёт XToolkitAmbiguous —
   *  поэтому сначала берём АКТИВНУЮ сессию (окно на переднем плане), и лишь потом общий Connect. */
  static AsyncConnection connect() throws Exception {
    try {
      AsyncConnection c = pfcAsyncConnection.AsyncConnection_GetActiveConnection();
      if (c != null) return c;
    } catch (Throwable t) {
      System.out.println("(активной сессии нет: " + t + ")");
    }
    return pfcAsyncConnection.AsyncConnection_Connect(null, null, null, 60);
  }

  /** ТОЧНАЯ ПРОБА ОТКРЫТИЯ: почему Creo не берёт чертёж (перебор всех способов). */
  static String seq2str(com.ptc.cipjava.stringseq q) {
    if (q == null) return "[]";
    StringBuilder b = new StringBuilder("[");
    try {
      for (int i = 0; i < q.getarraysize(); i++) b.append(i > 0 ? ", " : "").append(q.get(i));
    } catch (Throwable t) { b.append("err:").append(t); }
    return b.append("]").toString();
  }

  static void probeOpen(Session s, String dir, String name) throws Exception {
    System.out.println("ПРОБА ОТКРЫТИЯ: " + dir + " | " + name);
    try { System.out.println("  Creo видит .drw в папке: " + seq2str(s.ListFiles(dir, com.ptc.pfc.pfcSession.FileListOpt.FILE_LIST_LATEST, "drw"))); }
    catch (Throwable t) { System.out.println("  ListFiles(drw) err: " + t); }
    try { System.out.println("  Creo видит .prt в папке: " + seq2str(s.ListFiles(dir, com.ptc.pfc.pfcSession.FileListOpt.FILE_LIST_LATEST, "prt"))); }
    catch (Throwable t) { System.out.println("  ListFiles(prt) err: " + t); }
    try { System.out.println("  Creo видит .asm в папке: " + seq2str(s.ListFiles(dir, com.ptc.pfc.pfcSession.FileListOpt.FILE_LIST_LATEST, "asm"))); }
    catch (Throwable t) { System.out.println("  ListFiles(asm) err: " + t); }

    File f = new File(dir);
    File ver = newest(f, name, "drw");
    System.out.println("  файл на диске: " + (ver == null ? "НЕТ (!)" : ver.getPath() + " (" + ver.length() + " б)"));
    System.out.println("  модель рядом: prt=" + (newest(f, name, "prt") != null) + ", asm=" + (newest(f, name, "asm") != null));

    String[] how = {"по имени модели", "по файлу без версии", "по файлу с версией", "OpenFile по файлу"};
    s.ChangeDirectory(dir);
    for (int k = 0; k < 4; k++) {
      Model m = null;
      try {
        if (k == 0) m = s.RetrieveModel(pfcModel.ModelDescriptor_Create(ModelType.MDL_DRAWING, name, null));
        else if (k == 1) m = s.RetrieveModel(pfcModel.ModelDescriptor_CreateFromFileName(new File(dir, name + ".drw").getPath()));
        else if (k == 2 && ver != null) m = s.RetrieveModel(pfcModel.ModelDescriptor_CreateFromFileName(ver.getPath()));
        else if (k == 3) { s.OpenFile(pfcModel.ModelDescriptor_CreateFromFileName(new File(dir, name + ".drw").getPath())); }
        if (k == 3) System.out.println("  4) OpenFile по файлу: ОК (окно открыто)");
        else {
          System.out.println("  " + (k + 1) + ") " + how[k] + ": ОК → file=" + m.GetFileName() +
                             " common=" + m.GetCommonName() + " full=" + m.GetFullName());
          m.Erase();
        }
      } catch (Throwable t) {
        System.out.println("  " + (k + 1) + ") " + how[k] + ": " + t);
      }
    }
  }

  /** Проба по СПИСКУ из файла (UTF-8): строки «<папка>|<имя>», '#' — комментарий.
   *  Так пути с кириллицей не проходят через cmd и не ломаются кавычками. */
  static void probeOpenFile(Session s, String listFile) throws Exception {
    java.util.List<String> ls = Files.readAllLines(Paths.get(listFile), StandardCharsets.UTF_8);
    for (String ln : ls) {
      ln = ln.trim();
      if (ln.isEmpty() || ln.startsWith("#")) continue;
      int bar = ln.lastIndexOf('|');
      if (bar < 0) continue;
      probeOpen(s, ln.substring(0, bar).trim(), ln.substring(bar + 1).trim());
      System.out.println();
    }
  }

  /** ПРОБА: создать параметр в модели (без сохранения) — разбор отказов Creo.
   *  Значение `SPACE` означает один пробел (иначе cmd съедает его). */
  static void mkParam(Session s, String file, String pname, String pval) throws Exception {
    // метки вместо кириллицы в аргументах (cmd их портит)
    if (pname.equals("T1")) pname = "РОЛЬ_В_ЛИТЕЙНОЙ_СИСТЕМЕ";
    if (pname.equals("T2")) pname = "РОЛЬ_ТЕСТ";
    if (pval.equals("SPACE")) pval = " ";
    if (pval.equals("EMPTY")) pval = "";
    if (pval.equals("V1")) pval = "Литниковая_система";
    Model m = null;
    try {
      m = openAny(s, new File(file));
      System.out.println("модель: " + m.GetFileName());
      System.out.println("имя параметра: «" + pname + "» (длина " + pname.length() + "), значение: '" + pval + "'");
      try {
        Parameter p = m.CreateParam(pname, toParamValue(pval));
        System.out.println("СОЗДАН: " + p.GetName() + " = '" + paramValue(p) + "'");
      } catch (Throwable t) {
        System.out.println("ОТКАЗ: " + t);
      }
      try { m.Erase(); System.out.println("(модель убрана БЕЗ сохранения)"); } catch (Throwable t) { }
    } catch (Throwable t) { System.out.println("не открылась: " + t); }
  }

  /** ПРОИЗВОДСТВО ПО ФАКТАМ Creo: модель .mfg / тип MDL_MFG, либо в составе есть компоненты
   *  с ролями ЗАГОТОВКА (0), ссылочная модель (1), оснастка (2) — это и есть «кто есть кто».
   *  Нужен, чтобы не «лечить» производственные сборки как обычные. */
  static boolean prodByFacts(Model m) {
    try { if (m instanceof com.ptc.pfc.pfcMFG.MFG) return true; } catch (Throwable t) { }
    try { if (m.GetType().getValue() == ModelType._MDL_MFG) return true; } catch (Throwable t) { }
    try {
      if (m.GetFileName().toLowerCase().endsWith(".mfg")) return true;
    } catch (Throwable t) { }
    try {
      com.ptc.pfc.pfcModelItem.ModelItems items =
          m.ListItems(com.ptc.pfc.pfcModelItem.ModelItemType.ITEM_FEATURE);
      for (int i = 0; i < items.getarraysize(); i++) {
        com.ptc.pfc.pfcModelItem.ModelItem it = items.get(i);
        if (!(it instanceof com.ptc.pfc.pfcComponentFeat.ComponentFeat)) continue;
        try {
          int ct = ((com.ptc.pfc.pfcComponentFeat.ComponentFeat) it).GetCompType().getValue();
          if (ct == 0 || ct == 1 || ct == 2) return true;   // заготовка / ссылочная модель / оснастка
        } catch (Throwable t) { }
      }
    } catch (Throwable t) { }
    return false;
  }

  /** «КТО ЕСТЬ КТО» (только чтение): по каждой сборке/обработке — состав с РОЛЯМИ компонентов
   *  из Creo: заготовка (COMPONENT_WORKPIECE=0), ссылочная модель (REF_MODEL=1), оснастка (FIXTURE=2),
   *  формообразующие/стержни/литьё (3..11) — подсказка Давыдовки, проверено в нашем API. */
  static void roles(Session s, String root) throws Exception {
    File dir = new File(root);
    if (!dir.isDirectory()) { System.out.println("нет папки: " + root); return; }
    List<File> models = collectModels(dir, true);
    System.out.println("моделей к разбору: " + models.size() + " (лимит " + LIMIT + ")");
    String cwd0 = null; try { cwd0 = s.GetCurrentDirectory(); } catch (Throwable t) { }
    int n = 0;
    for (File f : models) {
      if (n >= LIMIT) break;
      if (!f.getName().toLowerCase().matches(".*\\.(asm|mfg)(\\.\\d+)?$")) continue;
      Model m = null;
      try {
        m = openAny(s, f);
        n++;
        boolean mfg = false;
        try { mfg = (m.GetType().getValue() == ModelType._MDL_MFG); } catch (Throwable t) { }
        boolean mfgObj = false;
        try { mfgObj = (m instanceof com.ptc.pfc.pfcMFG.MFG); } catch (Throwable t) { }
        System.out.println("  " + f.getName() + " — " + m.GetType() +
                           (mfg || mfgObj ? "  [ПРОИЗВОДСТВЕННАЯ: " + (mfgObj ? "объект pfcMFG" : "тип MDL_MFG") + "]" : ""));
        // Для .mfg идём через solid внутри обработки (у самой модели ListItems бросает XUnimplemented)
        com.ptc.pfc.pfcSolid.Solid host = null;
        try {
          if (mfgObj) host = ((com.ptc.pfc.pfcMFG.MFG) m).GetSolid();
          else if (m instanceof com.ptc.pfc.pfcSolid.Solid) host = (com.ptc.pfc.pfcSolid.Solid) m;
        } catch (Throwable t) { System.out.println("      (solid обработки не получен: " + t + ")"); }
        if (host != null) {
          // оснастка — признаки наладки (FEATTYPE_FIXTURE_SETUP)
          try {
            com.ptc.pfc.pfcFeature.Features fx =
                host.ListFeaturesByType(Boolean.TRUE, com.ptc.pfc.pfcFeature.FeatureType.FEATTYPE_FIXTURE_SETUP);
            if (fx != null && fx.getarraysize() > 0)
              System.out.println("      признаков наладки (FIXTURE_SETUP): " + fx.getarraysize());
          } catch (Throwable t) { }
        }
        Model src = host != null ? host : m;
        com.ptc.pfc.pfcModelItem.ModelItems items =
            src.ListItems(com.ptc.pfc.pfcModelItem.ModelItemType.ITEM_FEATURE);
        for (int i = 0; i < items.getarraysize(); i++) {
          com.ptc.pfc.pfcModelItem.ModelItem it = items.get(i);
          if (!(it instanceof com.ptc.pfc.pfcComponentFeat.ComponentFeat)) continue;
          com.ptc.pfc.pfcComponentFeat.ComponentFeat cf = (com.ptc.pfc.pfcComponentFeat.ComponentFeat) it;
          String nm = "?";
          try { nm = cf.GetModelDescr().GetFileName(); } catch (Throwable t) { }
          String role = "?";
          try {
            int ct = cf.GetCompType().getValue();
            role = ct == 0 ? "ЗАГОТОВКА" : ct == 1 ? "ссылочная модель" : ct == 2 ? "ОСНАСТКА (приспособление)"
                 : ct == 3 ? "плита формы" : ct == 4 ? "формообразующая" : ct == 5 ? "сборка формы"
                 : ct == 6 ? "сборочная единица" : ct == 7 ? "сборка отливки" : ct == 8 ? "блок штампа"
                 : ct == 9 ? "деталь штампа" : ct == 10 ? "СТЕРЖЕНЬ" : ct == 11 ? "результат литья"
                 : ct == 12 ? "из движения" : ct == 13 ? "без опр. допущений" : "нет роли (" + ct + ")";
          } catch (Throwable t) { }
          System.out.println("      " + nm + "  —  " + role);
        }
      } catch (Throwable t) {
        System.out.println("  " + f.getName() + ": не открылась (" + t + ")");
      } finally {
        if (m != null) { try { m.Erase(); } catch (Throwable t) { } }
      }
    }
    try { if (cwd0 != null) s.ChangeDirectory(cwd0); } catch (Throwable t) { }
    System.out.println("ИТОГО разобрано сборок: " + n);
  }

  /** ПРОБА: производственная модель или нет — по НЕОСПОРИМЫМ фактам (расширение `.mfg`,
   *  объект `pfcMFG.MFG`), а НЕ по параметрам. Печатает сравнение с писаными ТИП/ПАРТИЯ. */
  static void mfgCheck(Session s, String root) throws Exception {
    File dir = new File(root);
    if (!dir.isDirectory()) { System.out.println("нет папки: " + root); return; }
    List<File> files = new ArrayList<>();
    Files.walk(dir.toPath(), 6).forEach(p -> {
      String n = p.getFileName().toString().toLowerCase();
      if (n.matches(".*\\.(prt|asm|mfg)(\\.\\d+)?$") && !n.matches("\\d{8}_\\d{6}_.*")) files.add(p.toFile());
    });
    System.out.println("файл | тип(код) | объект MFG | .mfg | ТИП (писаный) | ПАРТИЯ (писаный)");
    int n = 0;
    for (File f : files) {
      if (n >= LIMIT) break;
      String fn = f.getName().toLowerCase();
      boolean mfgFile = fn.matches(".*\\.mfg(\\.\\d+)?$");
      Model m = null;
      try {
        m = openAny(s, f);
        n++;
        boolean mfgObj = (m instanceof com.ptc.pfc.pfcMFG.MFG);
        Map<String, String> par = paramsRaw(m);
        String tip = par.get("ТИП");
        System.out.println("  " + f.getName() + " | " + m.GetType().getValue() + " | " + mfgObj + " | " + mfgFile +
                           " | «" + (tip == null ? "-" : tip.trim()) + "» | " +
                           (par.containsKey("ПАРТИЯ") ? par.get("ПАРТИЯ") : "-"));
      } catch (Throwable t) {
        System.out.println("  " + f.getName() + " | не открылась: " + t);
      } finally {
        if (m != null) { try { m.Erase(); } catch (Throwable t) { } }
      }
    }
    System.out.println("ИТОГО просмотрено: " + n);
  }

  /** ПРОВЕРКА ТИП: у детали «Деталь», у сборки «Сборка» — только чтение, быстрый отчёт.
   *  Нужна для аудита дома: где ТИП стоит неверно или отсутствует. */
  static void typCheck(Session s, String root) throws Exception {
    File dir = new File(root);
    if (!dir.isDirectory()) { System.out.println("нет папки: " + root); return; }
    List<File> models = collectModels(dir, true);   // в аудите смотрим и .mfg (производственные модели)
    System.out.println("моделей к проверке: " + models.size() + " (лимит " + LIMIT + ")");
    int bad = 0, n = 0, noTyp = 0, prod = 0;
    String cwd0 = null; try { cwd0 = s.GetCurrentDirectory(); } catch (Throwable t) { }
    for (File f : models) {
      if (n >= LIMIT) { System.out.println("…лимит достигнут"); break; }
      boolean isAsm = f.getName().toLowerCase().matches(".*\\.asm(\\.\\d+)?$");
      String want = isAsm ? "Сборка" : "Деталь";
      Model m = null;
      try {
        m = openAny(s, f);
        n++;
        Map<String, String> pp = paramsRaw(m);
        String have = pp.get("ТИП");
        boolean mfgFile = f.getName().toLowerCase().matches(".*\\.mfg(\\.\\d+)?$");
        boolean isProd = mfgFile || prodByFacts(m) || (have != null && have.trim().equalsIgnoreCase("Производство"))
                         || pp.containsKey("ПАРТИЯ");
        if (isProd) {
          prod++;
          String kind = mfgFile || prodByFacts(m) ? "производственная (факты Creo)" : "оснастка (маркеры дома)";
          System.out.println("  " + f.getName() + ": " + kind + ", ТИП = «" + (have == null ? "нет" : have.trim()) +
                             "» — не трогаем");
        } else if (have == null) {
          noTyp++;
          System.out.println("  " + f.getName() + ": ТИП отсутствует (надо «" + want + "»)");
        } else if (!want.equalsIgnoreCase(have.trim())) {
          bad++;
          System.out.println("  " + f.getName() + ": ТИП = «" + have.trim() + "», надо «" + want + "»");
        }
      } catch (Throwable t) {
        System.out.println("  " + f.getName() + ": не открылась (" + t + ")");
      } finally {
        if (m != null) { try { m.Erase(); } catch (Throwable t) { } }
      }
    }
    try { if (cwd0 != null) s.ChangeDirectory(cwd0); } catch (Throwable t) { }
    System.out.println("\nИТОГО: проверено " + n + ", неверный ТИП " + bad + ", ТИП отсутствует " + noTyp +
                       ", производственных (не трогаем) " + prod);
  }

  /** ПРОБА: поставить значение существующему параметру (метки вместо кириллицы). */
  static void setParam(Session s, String file, String pname, String pval, boolean save) throws Exception {
    if (pname.equals("TYP")) pname = "ТИП";
    if (pval.equals("ASM")) pval = "Сборка";
    if (pval.equals("PART")) pval = "Деталь";
    Model m = null;
    try {
      m = openAny(s, new File(file));
      System.out.println("модель: " + m.GetFileName());
      try {
        Parameter p = m.GetParam(pname);
        System.out.println("было: " + p.GetName() + " = '" + paramValue(p) + "'");
        p.SetValue(toParamValue(pval));
        System.out.println("стало: " + p.GetName() + " = '" + paramValue(p) + "'");
        if (save) { m.Save(); System.out.println("сохранено"); }
      } catch (Throwable t) { System.out.println("ОТКАЗ: " + t); }
      try { m.Erase(); } catch (Throwable t) { }
    } catch (Throwable t) { System.out.println("не открылась: " + t); }
  }

  static boolean hasFlag(String[] a, String f) {
    for (String x : a) if (x.equalsIgnoreCase(f)) return true;
    return false;
  }

  /** ЧЕСАЛКА: добавить недостающие параметры и уравнения по ЭТАЛОНУ.
   *  Без --apply — только ПЛАН (ничего не пишет). С --apply: копия pre_, правка, регенерация, сохранение. */
  static void comb(Session s, String root, String cfgPath, boolean apply, boolean emptyFirst) throws Exception {
    File dir = new File(root);
    if (!dir.isDirectory()) { System.out.println("нет папки: " + root); return; }
    Map<String, String> cfg = parseConfig(cfgPath);
    File tplPart = resolveTpl(cfg.get("template_solidpart"));
    File tplAsm = resolveTpl(cfg.get("template_designasm"));
    Ref refPart = tplPart == null ? null : readRef(s, tplPart);
    Ref refAsm = tplAsm == null ? null : readRef(s, tplAsm);
    System.out.println("ЭТАЛОН детали: " + (tplPart == null ? "нет" : tplPart.getPath()));
    System.out.println("ЭТАЛОН сборки: " + (tplAsm == null ? "нет" : tplAsm.getPath()));
    if (refPart == null && refAsm == null) { System.out.println("нет эталонов — нечего делать"); return; }
    System.out.println("в эталоне детали: параметров " + (refPart == null ? 0 : refPart.par.size()) +
                       ", уравнений " + (refPart == null ? 0 : refPart.rel.size()) +
                       ", постреген. " + (refPart == null ? 0 : refPart.post.size()));
    System.out.println("в эталоне сборки: параметров " + (refAsm == null ? 0 : refAsm.par.size()) +
                       ", уравнений " + (refAsm == null ? 0 : refAsm.rel.size()) +
                       ", постреген. " + (refAsm == null ? 0 : refAsm.post.size()));
    System.out.println("режим: " + (apply ? "ПРИМЕНЕНИЕ (правка и сохранение)" : "ПЛАН (только чтение)"));
    System.out.println("вариантов (ограничений) в эталонах: деталь " +
                       (refPart == null ? 0 : refPart.enumVals.size()) + ", сборка " +
                       (refAsm == null ? 0 : refAsm.enumVals.size()));
    restrictions(s, tplPart, "деталь");
    restrictions(s, tplAsm, "сборка");
    List<File> models = collectModels(dir);
    System.out.println("моделей к проверке: " + models.size() + " (лимит " + LIMIT + ")\n");
    int planned = 0, changed = 0, errs = 0, checked = 0, typFixed = 0;
    String cwd0 = null; try { cwd0 = s.GetCurrentDirectory(); } catch (Throwable t) { }
    for (File f : models) {
      if (checked >= LIMIT) { System.out.println("…лимит достигнут"); break; }
      boolean isAsm = f.getName().toLowerCase().matches(".*\\.asm(\\.\\d+)?$");
      Ref ref = isAsm ? refAsm : refPart;
      if (ref == null) continue;
      if (tplPart != null && f.equals(tplPart)) continue;
      if (tplAsm != null && f.equals(tplAsm)) continue;
      Model m = null;
      try {
        m = openAny(s, f);
        checked++;
        List<String> rel = relations(m, false), post = relations(m, true);
        Map<String, String> par = paramsRaw(m);
        List<String> addRel = missing(ref.rel, rel), addPost = missing(ref.post, post);
        Map<String, String> addPar = new LinkedHashMap<>();
        List<String> skipped = new ArrayList<>();
        // ПРОИЗВОДСТВО. Неоспоримый признак — РАСШИРЕНИЕ `.mfg` (Creo: ProMdlSubtypeGet / PROMDLSTYPE_MFG_*).
        // Маркеры дома (`ТИП=Производство`, `ПАРТИЯ`) — только подсказка: природу по ним не доказать,
        // поэтому ТИП у такой оснастки НЕ трогаем (слово хозяина 23.09.2026: в производство пока не лезем).
        String fnl = f.getName().toLowerCase();
        boolean mfgFile = fnl.matches(".*\\.mfg(\\.\\d+)?$");
        String haveTyp0 = par.get("ТИП");
        boolean prodFacts = mfgFile || prodByFacts(m);
        boolean houseProd = prodFacts || (haveTyp0 != null && haveTyp0.trim().equalsIgnoreCase("Производство"))
                            || par.containsKey("ПАРТИЯ");
        for (Map.Entry<String, String> e : ref.par.entrySet()) {
          if (par.containsKey(e.getKey())) continue;
          if (e.getKey().trim().equalsIgnoreCase("ТИП")) continue;   // ТИП обрабатываем ниже
          String v = valueFor(e.getKey(), e.getValue(), isAsm, ref.enumVals.get(e.getKey()), emptyFirst);
          if (v == null) skipped.add(e.getKey());
          else addPar.put(e.getKey(), v);
        }
        // ТИП: у детали «Деталь», у обычной сборки «Сборка», у производственной модели (.mfg) «Производство».
        String wantTyp = mfgFile ? "Производство" : (isAsm ? "Сборка" : "Деталь");
        String haveTyp = par.get("ТИП");
        boolean fixTyp = !houseProd && !mfgFile && (haveTyp != null) && !wantTyp.equalsIgnoreCase(haveTyp.trim());
        if (haveTyp == null && !houseProd && !mfgFile) addPar.put("ТИП", wantTyp);   // создать с нужным значением
        if (addRel.isEmpty() && addPost.isEmpty() && addPar.isEmpty() && skipped.isEmpty() && !fixTyp) continue;
        planned++;
        System.out.println("  " + f.getName() + ": +параметров " + addPar.size() + ", +уравнений " + addRel.size() +
                           ", +постреген. " + addPost.size() + (fixTyp ? ", ТИП исправить" : ""));
        if (!addPar.isEmpty()) System.out.println("      параметры:  " + addPar.keySet());
        if (fixTyp) System.out.println("      ТИП: «" + haveTyp.trim() + "» → «" + wantTyp +
                                       "» (по природе модели; параметр ограниченный)");
        if (houseProd) System.out.println("      ПРОИЗВОДСТВЕННАЯ " + (prodFacts ? "(факты Creo)" : "(маркеры дома)") +
                                          " — ТИП НЕ трогаем");
        if (mfgFile) System.out.println("      .mfg — производственная модель (ТИП = Производство)");
        if (!skipped.isEmpty())
          System.out.println("      ПРОПУЩЕНЫ (ограничены, пустое значение Creo через API не даёт — ставь руками " +
                             "в диалоге «Параметры» или запусти с --empty-first): " + skipped);
        if (!addRel.isEmpty()) System.out.println("      уравнения:  " + addRel);
        if (!addPost.isEmpty()) System.out.println("      постреген.: " + addPost);
        System.out.flush();
        if (!apply) continue;
        backupPre(f);
        int okp = 0;
        if (fixTyp) {
          try { m.GetParam("ТИП").SetValue(toParamValue(wantTyp)); typFixed++;
                System.out.println("      ТИП исправлен: «" + haveTyp.trim() + "» → «" + wantTyp + "»"); }
          catch (Throwable t) { System.out.println("      ТИП не исправлен: " + t); }
        }
        for (Map.Entry<String, String> e : addPar.entrySet()) {
          try { m.CreateParam(e.getKey(), toParamValue(e.getValue())); okp++; }
          catch (Throwable t) {
            System.out.println("      параметр «" + e.getKey() + "» не создан (значение '" + e.getValue() +
                               "', разрешено " + ref.enumVals.get(e.getKey()) + "): " + t);
          }
        }
        if (!addRel.isEmpty()) {
          com.ptc.cipjava.stringseq seq = com.ptc.cipjava.stringseq.create();
          for (String x : rel) seq.append(x);
          for (String x : addRel) seq.append(x);
          m.SetRelations(seq);
        }
        if (!addPost.isEmpty()) {
          com.ptc.cipjava.stringseq seq = com.ptc.cipjava.stringseq.create();
          for (String x : post) seq.append(x);
          for (String x : addPost) seq.append(x);
          m.SetPostRegenerationRelations(seq);
        }
        try {
          if (m instanceof com.ptc.pfc.pfcSolid.Solid)
            ((com.ptc.pfc.pfcSolid.Solid) m).Regenerate(
                com.ptc.pfc.pfcSolid.pfcSolid.RegenInstructions_Create(Boolean.FALSE, Boolean.TRUE, null));
        } catch (Throwable t) { System.out.println("      регенерация: " + t); }
        m.Save();
        changed++;
        // контроль: новая версия должна появиться ИМЕННО в этой папке (Creo мог взять модель из сессии)
        String fn = f.getName().toLowerCase();
        String bext = fn.contains(".asm") ? "asm" : "prt";
        String bbase = fn.replaceAll("\\.(prt|asm)(\\.\\d+)?$", "");
        File nv = newest(f.getParentFile(), bbase, bext);
        long age = nv == null ? -1 : (System.currentTimeMillis() - nv.lastModified()) / 1000;
        if (age < 0 || age > 180)
          System.out.println("      ВНИМАНИЕ: новой версии в этой папке не видно — возможно, Creo правил модель " +
                             "из другой папки (имя уже было в сессии). Проверь!");
        else
          System.out.println("      новая версия: " + nv.getName());
        System.out.println("      ИСПРАВЛЕНО: параметров +" + okp + ", уравнений +" + addRel.size() +
                           ", постреген. +" + addPost.size() + ", сохранено");
      } catch (Throwable t) {
        System.out.println("  ОШИБКА " + f.getName() + ": " + t);
        errs++;
      } finally {
        if (m != null) { try { m.Erase(); } catch (Throwable t) { } }
      }
    }
    try { if (cwd0 != null) s.ChangeDirectory(cwd0); } catch (Throwable t) { }
    System.out.println("\nИТОГО: проверено " + checked + ", к правке " + planned +
                       (apply ? (", исправлено " + changed) : " (план, ничего не менялось)") +
                       (typFixed > 0 ? ", ТИП исправлен: " + typFixed : "") + ", ошибок " + errs);
  }

  static List<File> collectModels(File dir) { return collectModels(dir, false); }

  /** Новейшие .prt/.asm (и .mfg, если withMfg) папки, глубина 6, кроме наших копий pre_. */
  static List<File> collectModels(File dir, boolean withMfg) {
    List<File> out = new ArrayList<>();
    try {
      Files.walk(dir.toPath(), 6).forEach(p -> {
        String n = p.getFileName().toString().toLowerCase();
        String parent = p.getParent() == null ? "" : p.getParent().toString().toLowerCase();
        if (parent.endsWith("\\_pre") || parent.endsWith("/_pre")) return;   // наши копии — не модели
        if (n.startsWith("pre_") || n.matches("\\d{8}_\\d{6}_.*")) return;   // копии pre_ и с меткой времени
        if (!n.matches(withMfg ? ".*\\.(prt|asm|mfg)(\\.\\d+)?$" : ".*\\.(prt|asm)(\\.\\d+)?$")) return;
        String base = n.replaceAll("\\.(prt|asm|mfg)(\\.\\d+)?$", "");
        File f = p.getParent().toFile();
        String ext = n.contains(".asm") ? "asm" : (n.contains(".mfg") ? "mfg" : "prt");
        File best = newest(f, base, ext);
        if (best != null && best.equals(p.toFile()) && !out.contains(best)) out.add(best);
      });
    } catch (Exception e) { System.out.println("обход: " + e); }
    Collections.sort(out);
    return out;
  }

  /** Значения параметров как есть (без пометки «из уравнения»). */
  static Map<String, String> paramsRaw(Model m) {
    Map<String, String> out = new LinkedHashMap<>();
    try {
      Parameters ps = m.ListParams();
      for (int i = 0; i < ps.getarraysize(); i++) {
        Parameter p = ps.get(i);
        out.put(p.GetName(), paramValue(p));
      }
    } catch (Throwable t) { }
    return out;
  }

  /** Перечислимые значения параметра (если есть ограничение) — из ЭТАЛОНА. */
  static List<String> enumOf(Parameter p) {
    try {
      com.ptc.pfc.pfcModelItem.ParameterRestriction r = p.GetRestriction();
      if (r instanceof com.ptc.pfc.pfcModelItem.ParameterEnumeration) {
        ParamValues vals = ((com.ptc.pfc.pfcModelItem.ParameterEnumeration) r).GetPermittedValues();
        List<String> vs = new ArrayList<>();
        for (int k = 0; k < vals.getarraysize(); k++) vs.add(vals.get(k).GetStringValue());
        return vs;
      }
    } catch (Throwable t) { }
    return null;
  }

  /** Значение нового параметра: из эталона; ТИП — по типу модели (Деталь/Сборка).
   *  Для ОГРАНИЧЕННОГО параметра: значение вне списка заменить на разрешённое;
   *  ПУСТОЕ значение Creo через API не принимает (пробы 23.09.2026) → вернём null = пропустить. */
  static String valueFor(String name, String refVal, boolean isAsm, List<String> allowed, boolean emptyFirst) {
    if (name != null && name.trim().equalsIgnoreCase("ТИП")) return isAsm ? "Сборка" : "Деталь";
    String v = refVal == null ? "" : refVal.trim();
    if (v.endsWith("(из уравнения)")) v = v.substring(0, v.lastIndexOf("(из уравнения)")).trim();
    if (v.equals("?")) v = "";
    if (allowed == null || allowed.isEmpty()) return v;
    if (!v.isEmpty()) {
      if (allowed.contains(v)) return v;
      return allowed.contains(" ") ? " " : allowed.get(0);
    }
    // пустое значение у ограниченного параметра
    if (emptyFirst) {
      for (String a : allowed) if (!a.trim().isEmpty()) return a;
    }
    return null;   // пропустить: Creo не даст создать
  }

  /** Строка → ParamValue: число, если похоже на число, иначе строка. */
  static ParamValue toParamValue(String v) throws Exception {
    String s = v == null ? "" : v.trim();
    try {
      if (s.matches("[-+]?\\d+"))
        return com.ptc.pfc.pfcModelItem.pfcModelItem.CreateIntParamValue(Integer.parseInt(s));
      if (s.matches("[-+]?\\d*[.,]\\d+"))
        return com.ptc.pfc.pfcModelItem.pfcModelItem.CreateDoubleParamValue(Double.parseDouble(s.replace(",", ".")));
    } catch (Throwable t) { }
    return com.ptc.pfc.pfcModelItem.pfcModelItem.CreateStringParamValue(s);
  }

  /** Копия файла перед правкой: <папка>\_pre\<дата_время>_<имя файла>. */
  static void backupPre(File f) {
    try {
      File d = new File(f.getParentFile(), "_pre");
      d.mkdirs();
      String stamp = new java.text.SimpleDateFormat("yyyyMMdd_HHmmss").format(new java.util.Date());
      File dst = new File(d, stamp + "_" + f.getName());
      Files.copy(f.toPath(), dst.toPath(), java.nio.file.StandardCopyOption.COPY_ATTRIBUTES);
      System.out.println("      копия перед правкой: " + dst.getPath());
    } catch (Throwable t) { System.out.println("      КОПИЯ НЕ СДЕЛАНА: " + t); }
  }

  /** ОГРАНИЧЕНИЯ параметров эталона (то, что нужно для файла .lst дома). */
  static void restrictions(Session s, File tpl, String label) {
    if (tpl == null) return;
    Model m = null;
    String cwd0 = null;
    try { cwd0 = s.GetCurrentDirectory(); } catch (Throwable t) { }
    try {
      m = openAny(s, tpl);
      Parameters ps = m.ListParams();
      List<String> lines = new ArrayList<>();
      for (int i = 0; i < ps.getarraysize(); i++) {
        Parameter p = ps.get(i);
        try {
          com.ptc.pfc.pfcModelItem.ParameterRestriction r = p.GetRestriction();
          if (r == null) continue;
          if (r instanceof com.ptc.pfc.pfcModelItem.ParameterEnumeration) {
            ParamValues vals = ((com.ptc.pfc.pfcModelItem.ParameterEnumeration) r).GetPermittedValues();
            List<String> vs = new ArrayList<>();
            for (int k = 0; k < vals.getarraysize(); k++) vs.add(vals.get(k).GetStringValue());
            lines.add("  " + p.GetName() + " → " + vs);
          } else {
            lines.add("  " + p.GetName() + " → " + r.GetType());
          }
        } catch (Throwable t) { }
      }
      System.out.println("ОГРАНИЧЕНИЯ эталона (" + label + ", " + lines.size() + "):");
      for (String l : lines) System.out.println(l);
    } catch (Throwable t) {
      System.out.println("ограничения (" + label + ") не прочитаны: " + t);
    } finally {
      if (m != null) { try { m.Erase(); } catch (Throwable t) { } }
      try { if (cwd0 != null) s.ChangeDirectory(cwd0); } catch (Throwable t) { }
    }
  }

  static void usage() {
    System.out.println("ЧЕСАЛКА (JLINK, без CREOSON):");
    System.out.println("  creo_comb.bat tpl-plan [config.pro]       - шаблоны из конфига: путь, файл, версия");
    System.out.println("  creo_comb.bat refs                        - уравнения и параметры ЭТАЛОНОВ (нужен Creo)");
    System.out.println("  creo_comb.bat dump <папка|файл> [имя]     - уравнения+параметры модели (нужен Creo)");
    System.out.println("  creo_comb.bat scan <папка> [config.pro]   - чего не хватает против шаблонов (только чтение)");
    System.out.println("  creo_comb.bat scan-here [config.pro]      - то же, но по ТЕКУЩЕЙ папке сессии (пути без кириллицы в аргументах)");
    System.out.println("  creo_comb.bat add <папка> [config.pro] [--apply] [--empty-first] - добавить недостающие параметры/уравнения");
    System.out.println("       (без --apply — только ПЛАН; с --apply — правка, копия pre_, сохранение;");
    System.out.println("        --empty-first — ограниченным параметрам ставить первое значение из списка, а не пропускать)");
  }

  static Map<String, String> parseConfig(String path) throws IOException {
    Map<String, String> m = new LinkedHashMap<>();
    for (String ln : Files.readAllLines(Paths.get(path), StandardCharsets.UTF_8)) {
      String t = ln.trim();
      if (t.isEmpty() || t.startsWith("!") || t.startsWith("#")) continue;
      int i = 0;
      while (i < t.length() && !Character.isWhitespace(t.charAt(i))) i++;
      if (i <= 0 || i >= t.length()) continue;
      m.put(t.substring(0, i).toLowerCase(), t.substring(i).trim());
    }
    return m;
  }

  /** Новейшая версия Creo-файла: <база>.<расширение>[.N] в папке. */
  static File newest(File dir, String base, String ext) {
    if (dir == null || !dir.isDirectory()) return null;
    File[] fs = dir.listFiles();
    if (fs == null) return null;
    File best = null;
    String rx = "(?i)^" + java.util.regex.Pattern.quote(base) + "\\." + ext + "(\\.\\d+)?$";
    for (File f : fs)
      if (f.isFile() && f.getName().matches(rx))
        if (best == null || f.lastModified() > best.lastModified()) best = f;
    return best;
  }

  /** Путь из config.pro -> существующий файл Creo (с учётом версий .N и смешанных слэшей). */
  static File resolveTpl(String value) {
    if (value == null || value.isEmpty()) return null;
    String v = value.replace('/', File.separatorChar).replace('\\', File.separatorChar);
    if (v.contains("$PRO_DIRECTORY")) return null;   // подстановка каталога Creo — проверить в сессии
    File f = new File(v);
    File dir = f.getParentFile();
    String name = f.getName();
    int dot = name.lastIndexOf('.');
    if (dot < 0) return null;
    return newest(dir, name.substring(0, dot), name.substring(dot + 1));
  }

  static void tplPlan(String cfgPath) {
    System.out.println("ЧЕСАЛКА: план шаблонов (эталонов)");
    File cfg = new File(cfgPath);
    System.out.println("config.pro: " + (cfg.isFile() ? ("ЕСТЬ " + cfg.length() + " б  ") : "НЕТ  ") + cfgPath);
    if (!cfg.isFile()) return;
    Map<String, String> m;
    try { m = parseConfig(cfgPath); } catch (Exception e) { System.out.println("не прочитать: " + e); return; }
    System.out.println();
    for (String k : TPL_KEYS) {
      String v = m.get(k);
      if (v == null) { System.out.println(String.format("  %-24s — в конфиге не задан", k)); continue; }
      File f = resolveTpl(v);
      String st;
      if (v.contains("$PRO_DIRECTORY")) st = "ПЕРЕМЕННАЯ $PRO_DIRECTORY (каталог Creo) — проверить в сессии";
      else if (f == null) st = "ФАЙЛА НЕТ (битая настройка!)";
      else st = "ЕСТЬ " + f.length() + " б   " + f.getName();
      System.out.println(String.format("  %-24s %s", k, st));
      System.out.println(String.format("  %-24s   прописано: %s", "", v));
    }
  }

  /** Открыть модель по файлу или по имени+папке (только чтение, без сохранения). */
  static Model openModel(Session s, String dir, String name) throws Exception {
    if (name == null || name.isEmpty()) {
      File any = new File(dir);
      if (any.isFile()) return openAny(s, any);   // версия в имени (.asm.1) открывается через openAny
      throw new Exception("укажите папку и имя модели, или путь к файлу");
    }
    s.ChangeDirectory(dir);
    boolean asm = newest(new File(dir), name, "asm") != null && newest(new File(dir), name, "prt") == null;
    ModelType t = asm ? ModelType.MDL_ASSEMBLY : ModelType.MDL_PART;
    try {
      return s.RetrieveModel(pfcModel.ModelDescriptor_Create(t, name, null));
    } catch (Throwable e1) {
      File f = asm ? newest(new File(dir), name, "asm") : newest(new File(dir), name, "prt");
      if (f == null) throw new Exception("нет файла " + name + " в " + dir + " (" + e1 + ")");
      return s.RetrieveModel(pfcModel.ModelDescriptor_CreateFromFileName(f.getPath()));
    }
  }

  static List<String> toList(stringseq seq) throws Exception {
    List<String> out = new ArrayList<>();
    if (seq == null) return out;
    for (int i = 0; i < seq.getarraysize(); i++) out.add(seq.get(i));
    return out;
  }

  /** Нормализация уравнения для сравнения: без пробелов/регистра/точек с запятой. */
  static String norm(String rel) {
    return (rel == null ? "" : rel).replaceAll("\\s+", "").replace(";", "").toLowerCase();
  }

  static List<String> relations(Model m, boolean post) {
    try { return toList(post ? m.GetPostRegenerationRelations() : m.GetRelations()); }
    catch (Throwable t) { return new ArrayList<>(); }
  }

  static String paramValue(Parameter p) {
    try {
      ParamValue v = p.GetValue();
      switch (v.Getdiscr().getValue()) {
        case ParamValueType._PARAM_STRING: return v.GetStringValue();
        case ParamValueType._PARAM_INTEGER: return String.valueOf(v.GetIntValue());
        case ParamValueType._PARAM_DOUBLE: return String.valueOf(v.GetDoubleValue());
        case ParamValueType._PARAM_BOOLEAN: return String.valueOf(v.GetBoolValue());
        default: return v.GetStringValue();
      }
    } catch (Throwable t) { return "?"; }
  }

  static Map<String, String> params(Model m) {
    Map<String, String> out = new LinkedHashMap<>();
    try {
      Parameters ps = m.ListParams();
      for (int i = 0; i < ps.getarraysize(); i++) {
        Parameter p = ps.get(i);
        String val = paramValue(p);
        boolean rel = false;
        try { rel = p.GetIsRelationDriven(); } catch (Throwable t) { }
        out.put(p.GetName(), val + (rel ? "  (из уравнения)" : ""));
      }
    } catch (Throwable t) { }
    return out;
  }

  static void dump(Session s, String dir, String name) throws Exception {
    Model m = openModel(s, dir, name);
    System.out.println("модель: " + m.GetFileName() + "   тип: " + m.GetType() + " (код " + m.GetType().getValue() + ")");
    List<String> rel = relations(m, false), post = relations(m, true);
    System.out.println("\nУРАВНЕНИЯ (" + rel.size() + "):");
    for (int i = 0; i < rel.size(); i++) System.out.println("  " + (i + 1) + ") " + rel.get(i));
    System.out.println("\nУРАВНЕНИЯ ПОСТРЕГЕНЕРАЦИИ (" + post.size() + "):");
    for (int i = 0; i < post.size(); i++) System.out.println("  " + (i + 1) + ") " + post.get(i));
    Map<String, String> p = params(m);
    System.out.println("\nПАРАМЕТРЫ (" + p.size() + "):");
    for (Map.Entry<String, String> e : p.entrySet())
      System.out.println("  " + e.getKey() + " = " + e.getValue());
    System.out.println("\nОГРАНИЧЕНИЯ в модели:");
    try {
      Parameters ps = m.ListParams();
      int nres = 0;
      for (int i = 0; i < ps.getarraysize(); i++) {
        Parameter pr = ps.get(i);
        try {
          com.ptc.pfc.pfcModelItem.ParameterRestriction r = pr.GetRestriction();
          if (r == null) continue;
          nres++;
          if (r instanceof com.ptc.pfc.pfcModelItem.ParameterEnumeration) {
            ParamValues vals = ((com.ptc.pfc.pfcModelItem.ParameterEnumeration) r).GetPermittedValues();
            List<String> vs = new ArrayList<>();
            for (int k = 0; k < vals.getarraysize(); k++) vs.add(vals.get(k).GetStringValue());
            System.out.println("  " + pr.GetName() + " → " + vs);
          } else {
            System.out.println("  " + pr.GetName() + " → " + r.GetType());
          }
        } catch (Throwable t) { }
      }
      if (nres == 0) System.out.println("  (нет)");
    } catch (Throwable t) { System.out.println("  (не прочитались: " + t + ")"); }
  }

  /** Показать ЭТАЛОНЫ: уравнения и параметры шаблонов из config.pro (без аргументов-путей). */
  static void refs(Session s, String cfgPath) throws Exception {
    Map<String, String> cfg = parseConfig(cfgPath);
    String[] keys = {"template_solidpart", "template_designasm", "template_sheetmetalpart"};
    for (String k : keys) {
      File f = resolveTpl(cfg.get(k));
      System.out.println("\n=== " + k + " -> " + (f == null ? "НЕ НАЙДЕН (" + cfg.get(k) + ")" : f.getPath()));
      if (f == null) continue;
      Ref r = readRef(s, f);
      System.out.println("уравнения (" + r.rel.size() + "):");
      for (String x : r.rel) System.out.println("   " + x.trim());
      System.out.println("уравнения пострегенерации (" + r.post.size() + "):");
      for (String x : r.post) System.out.println("   " + x.trim());
      System.out.println("параметры (" + r.par.size() + "):");
      for (Map.Entry<String, String> e : r.par.entrySet())
        System.out.println("   " + e.getKey() + " = " + e.getValue());
    }
  }

  static void scan(Session s, String root, String cfgPath) throws Exception {
    File dir = new File(root);
    if (!dir.isDirectory()) { System.out.println("нет папки: " + root); return; }
    Map<String, String> cfg = parseConfig(cfgPath);
    String cwd0 = null;
    try { cwd0 = s.GetCurrentDirectory(); } catch (Throwable t) { }

    File tplPart = resolveTpl(cfg.get("template_solidpart"));
    File tplAsm = resolveTpl(cfg.get("template_designasm"));
    System.out.println("ЭТАЛОН детали  : " + (tplPart == null ? "не найден" : tplPart.getPath()));
    System.out.println("ЭТАЛОН сборки  : " + (tplAsm == null ? "не найден" : tplAsm.getPath()));
    if (tplPart == null && tplAsm == null) { System.out.println("нет эталонов — нечего сравнивать"); return; }

    Ref refPart = tplPart == null ? null : readRef(s, tplPart);
    Ref refAsm = tplAsm == null ? null : readRef(s, tplAsm);
    if (refPart != null) System.out.println("в эталоне детали : уравнений " + refPart.rel.size() + ", пострег. " +
                                           refPart.post.size() + ", параметров " + refPart.par.size());
    if (refAsm != null) System.out.println("в эталоне сборки : уравнений " + refAsm.rel.size() + ", пострег. " +
                                          refAsm.post.size() + ", параметров " + refAsm.par.size());

    List<File> models = new ArrayList<>();
    try {
      Files.walk(dir.toPath(), 6).forEach(p -> {
        String n = p.getFileName().toString().toLowerCase();
        if (n.matches(".*\\.(prt|asm)(\\.\\d+)?$")) {
          String base = n.replaceAll("\\.(prt|asm)(\\.\\d+)?$", "");
          File f = p.getParent().toFile();
          File best = newest(f, base, n.contains(".asm") ? "asm" : "prt");
          if (best != null && best.equals(p.toFile()) && !models.contains(best)) models.add(best);
        }
      });
    } catch (Exception e) { System.out.println("обход: " + e); }
    System.out.println("\nмоделей к проверке: " + models.size() + " (лимит " + LIMIT + ")\n");

    int checked = 0, clean = 0;
    List<String> report = new ArrayList<>();
    for (File f : models) {
      if (checked >= LIMIT) { System.out.println("…лимит достигнут"); break; }
      boolean isAsm = f.getName().toLowerCase().matches(".*\\.asm(\\.\\d+)?$");
      Ref ref = isAsm ? refAsm : refPart;
      if (ref == null) continue;
      if (tplPart != null && f.equals(tplPart)) continue;
      if (tplAsm != null && f.equals(tplAsm)) continue;
      Model m = null;
      try {
        m = openAny(s, f);
        checked++;
        List<String> rel = relations(m, false), post = relations(m, true);
        Map<String, String> par = params(m);
        List<String> missRel = missing(ref.rel, rel), missPost = missing(ref.post, post);
        List<String> missPar = new ArrayList<>(), emptyPar = new ArrayList<>();
        for (String k : ref.par.keySet()) {
          if (!par.containsKey(k)) missPar.add(k);
          else if (par.get(k).startsWith("?")) emptyPar.add(k);
        }
        if (missRel.isEmpty() && missPost.isEmpty() && missPar.isEmpty() && emptyPar.isEmpty()) {
          clean++;
        } else {
          report.add(String.format("%-46s нет уравнений: %-3d пострег: %-3d нет параметров: %-3d пустые: %d",
                     f.getName(), missRel.size(), missPost.size(), missPar.size(), emptyPar.size()));
          if (!missRel.isEmpty()) report.add("        уравнения:  " + missRel);
          if (!missPost.isEmpty()) report.add("        постреген.: " + missPost);
          if (!missPar.isEmpty()) report.add("        параметры:  " + missPar);
          if (!emptyPar.isEmpty()) report.add("        пустые:     " + emptyPar);
        }
      } catch (Throwable t) {
        report.add(String.format("%-46s ОШИБКА открытия: %s", f.getName(), t));
      } finally {
        if (m != null) { try { m.Erase(); } catch (Throwable t) { } }
      }
    }
    System.out.println("ОТЧЁТ (проверено " + checked + ", в порядке " + clean + "):");
    for (String l : report) System.out.println("  " + l);
    if (report.isEmpty()) System.out.println("  — расхождений нет");
    try { if (cwd0 != null) s.ChangeDirectory(cwd0); } catch (Throwable t) { }
  }

  static List<String> missing(List<String> ref, List<String> have) {
    Set<String> h = new HashSet<>();
    for (String x : have) h.add(norm(x));
    List<String> out = new ArrayList<>();
    for (String r : ref) {
      String t = r == null ? "" : r.trim();
      if (t.isEmpty() || t.startsWith("/*") || t.startsWith("!")) continue;   // служебные строки — не требование
      if (!h.contains(norm(t))) out.add(t);
    }
    return out;
  }

  static class Ref {
    List<String> rel = new ArrayList<>(), post = new ArrayList<>();
    Map<String, String> par = new LinkedHashMap<>();
    Map<String, List<String>> enumVals = new LinkedHashMap<>();   // ограничения (варианты) из эталона
  }

  static Ref readRef(Session s, File f) {
    Ref r = new Ref();
    Model m = null;
    String cwd0 = null;
    try { cwd0 = s.GetCurrentDirectory(); } catch (Throwable t) { }
    try {
      m = openAny(s, f);
      r.rel = relations(m, false);
      r.post = relations(m, true);
      r.par = paramsRaw(m);
      try {
        Parameters ps = m.ListParams();
        for (int i = 0; i < ps.getarraysize(); i++) {
          Parameter p = ps.get(i);
          List<String> vals = enumOf(p);
          if (vals != null) r.enumVals.put(p.GetName(), vals);
        }
      } catch (Throwable t) { }
    } catch (Throwable t) {
      System.out.println("  эталон не открылся: " + f.getName() + " — " + t);
    } finally {
      if (m != null) { try { m.Erase(); } catch (Throwable t) { } }
      try { if (cwd0 != null) s.ChangeDirectory(cwd0); } catch (Throwable t) { }
    }
    return r;
  }
}
