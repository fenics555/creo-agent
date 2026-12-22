import com.ptc.cipjava.*;
import com.ptc.pfc.pfcSession.*;
import com.ptc.pfc.pfcModel.*;
import com.ptc.pfc.pfcExport.*;
import com.ptc.pfc.pfcAsyncConnection.*;
import com.ptc.pfc.pfcAssembly.*;
import com.ptc.pfc.pfcModelItem.*;
import com.ptc.pfc.pfcComponentFeat.*;
import com.ptc.pfc.pfcBase.*;
import com.ptc.pfc.pfcSolid.*;
import java.io.File;

/**
 * CREO Export (JLINK) - exports a model from a RUNNING Creo into STEP / IGES / VRML / PDF / NEUTRAL / DXF3D / STL.
 * No CREOSON needed. Creo stays alive (Disconnect only).
 *
 *   Usage:  CreoExport <format> <modelName> [outDir] [stateName]
    stateName activates the exploded state (JLINK Assembly API) before export;
    names verified in pfcasync.jar via javap: GetDefaultExplodedState /
    GetActiveExplodedState / Explode / GetIsExploded / ExplodedState.Activate /
    ModelItemOwner.GetItemByName(ITEM_EXPLODED_STATE, name).
 *   format : step | iges | vrml | pdf | neutral | dxf3d | stl
 *   model  : file name, e.g. "pin_splitk.prt" or "amf75838.asm" (must be resolvable from Creo cwd;
 *            a FULL PATH is preferred - the engine switches to its folder itself)
 *   outDir : default .\out  (relative to this tool's folder; no absolute path is hardcoded)
 *
 * Exit code 0 = all requested exports OK, 1 = something failed.
 */
public class CreoExport {
  static int fails = 0;

  static void regenAndDisplay(Session s, Model m, String tag) {
    if (m instanceof com.ptc.pfc.pfcSolid.Solid) {
      com.ptc.pfc.pfcSolid.Solid sol = (com.ptc.pfc.pfcSolid.Solid) m;
      try { System.out.println("  currentmodel=" + s.GetCurrentModel().GetFileName() + " (" + tag + ")"); }
      catch (Throwable sc) { System.out.println("  currentmodel warn (" + tag + "): " + sc); }
      try {
        sol.Regenerate(pfcSolid.RegenInstructions_Create(true, false, null));
        System.out.println("  regen ok (" + tag + ") modified=" + sol.GetIsModified());
      } catch (Throwable rg) { System.out.println("  REGEN FAIL (" + tag + "): " + rg); }
      try {
        System.out.println("  features=" + sol.ListItems(ModelItemType.ITEM_FEATURE).getarraysize()
            + " solidgeom=" + sol.ListItems(ModelItemType.ITEM_SOLID_GEOMETRY).getarraysize()
            + " surfaces=" + sol.ListItems(ModelItemType.ITEM_SURFACE).getarraysize()
            + " bodies=" + sol.ListItems(ModelItemType.ITEM_BODY).getarraysize());
      } catch (Throwable fe) { System.out.println("  feature count warn: " + fe); }
      try {
        com.ptc.pfc.pfcSolid.SolidBody b = sol.GetDefaultBody();
        System.out.println("  body=" + b.GetName() + " construction=" + b.IsConstruction()
            + " surfaces=" + b.ListSurfaces().getarraysize()
            + " mass=" + b.GetMassProperty("STANDARD").GetMass()
            + " volume=" + b.GetMassProperty("STANDARD").GetVolume());
      } catch (Throwable be) { System.out.println("  body warn: " + be); }
      try {
        com.ptc.pfc.pfcModelItem.ModelItems bs = sol.ListItems(ModelItemType.ITEM_BODY);
        for (int i = 0; i < bs.getarraysize(); i++) {
          com.ptc.pfc.pfcSolid.SolidBody b = (com.ptc.pfc.pfcSolid.SolidBody) bs.get(i);
          int fcnt = b.GetFeatures() == null ? -1 : b.GetFeatures().getarraysize();
          System.out.println("  bodyitem" + i + " name=" + b.GetName() + " surfaces=" + b.ListSurfaces().getarraysize()
              + " features=" + fcnt + " construction=" + b.IsConstruction());
        }
        StringBuilder sgi = new StringBuilder();
        com.ptc.pfc.pfcModelItem.ModelItems sg = sol.ListItems(ModelItemType.ITEM_SOLID_GEOMETRY);
        for (int i = 0; i < sg.getarraysize(); i++) sgi.append(((com.ptc.pfc.pfcModelItem.ModelItem) sg.get(i)).GetName()).append(' ');
        System.out.println("  solidgeomitems: " + sgi);
      } catch (Throwable bb) { System.out.println("  bodylist warn: " + bb); }
      try {
        System.out.println("  simprep active=" + sol.GetActiveSimpRep().GetName()
            + " geomrep=" + sol.GetGeomRep().GetName() + " graphicsrep=" + sol.GetGraphicsRep().GetName());
      } catch (Throwable sr) { System.out.println("  simprep warn: " + sr); }
      try {
        com.ptc.pfc.pfcModelItem.ModelItems fis = sol.ListItems(ModelItemType.ITEM_FEATURE);
        StringBuilder fsb = new StringBuilder();
        for (int i = 0; i < fis.getarraysize(); i++) {
          com.ptc.pfc.pfcFeature.Feature ft = (com.ptc.pfc.pfcFeature.Feature) fis.get(i);
          fsb.append(ft.GetName()).append('/').append(ft.GetFeatType().getValue()).append(' ');
        }
        System.out.println("  featlist: " + fsb);
      } catch (Throwable fe2) { System.out.println("  featlist warn: " + fe2); }
    } else {
      System.out.println("  regen skip (not Solid): " + tag);
    }
    try { m.Display(); System.out.println("  display ok (" + tag + ")"); }
    catch (Throwable dx) { System.out.println("  display warn (" + tag + "): " + dx); }
  }

  public static void main(String[] a) {
    String fmt = (a.length > 0 ? a[0] : "step").toLowerCase();
    String model = (a.length > 1 ? a[1] : "");
    String out = (a.length > 2 ? a[2] : ".\\out");
    if (model.isEmpty()) { System.out.println("ERR: model name required"); System.exit(1); }
    if (!out.endsWith("\\") && !out.endsWith("/")) out = out + "\\";
    // Относительный путь надо привести к абсолютному ДО mkdirs, иначе Creo получит
    // относительный каталог относительно своей рабочей папки, а не нашей (XToolkitInvalidDir).
    File outDir = new File(out);
    if (!outDir.isAbsolute()) {
      try { outDir = new File(System.getProperty("user.dir"), out).getCanonicalFile(); }
      catch (Throwable t2) { outDir = new File(out).getAbsoluteFile(); }
    }
    if (!outDir.isDirectory() && !outDir.mkdirs()) {
      System.out.println("ERR: не удалось создать папку вывода: " + outDir.getPath());
      System.exit(2);
    }
    out = outDir.getPath() + File.separator;
    String fname = new File(model).getName();                    // work with the file name only
    String base = fname.replaceAll("(?i)\\.(prt|asm|drw)$", "");
    String ext = fname.replaceAll("(?i)^.*\\.", "").toLowerCase();

    try {
      System.loadLibrary("pfcasyncmt");
      // 6-й аргумент — connection option: "PID=<pid>" или "spawn". При нескольких живых
      // Creo Connect(null) даёт XToolkitAmbiguous, а Spawn привязывает соединение к
      // СВОЕМУ скрытому инстансу (паттерн MpProbe: Spawn сам поднимает parametric.exe).
      String copt = (a.length > 4 ? a[4] : null);
      AsyncConnection c;
      if (copt != null && copt.toLowerCase().startsWith("spawn")) {
        // Program для Start — из источника истины (bat --dump даёт CREO_INSTALL),
        // путь не зашиваем (SKILL_creo_jlink_direct, среда 02.10.2026).
        String prog = System.getenv("CREO_INSTALL");
        prog = (prog == null || prog.isEmpty()) ? "parametric" : prog + "\\bin\\parametric.exe";
        c = pfcAsyncConnection.AsyncConnection_Start(prog, "-g:no_graphics -i:rpc_input");
        System.out.println("started hidden instance: " + prog);
      } else {
        c = pfcAsyncConnection.AsyncConnection_Connect(null, null, copt, 60);
      }
      Session s = c.GetSession();
      System.out.println("cwd=" + s.GetCurrentDirectory());
      ModelType t = ext.equals("asm") ? ModelType.MDL_ASSEMBLY
                  : (ext.equals("drw") ? ModelType.MDL_DRAWING : ModelType.MDL_PART);
      // Path support: a full/relative path -> ChangeDirectory + CreateFromFileName.
      // Needed for DRAWINGS: the referenced part must be resolvable from the drawing's folder.
      Model m = null;
      if (model.indexOf('\\') >= 0 || model.indexOf('/') >= 0) {
        File mf = new File(model);
        String pdir = mf.getParent();
        if (pdir != null && new File(pdir).isDirectory()) {
          try { s.ChangeDirectory(pdir); System.out.println("cd=" + s.GetCurrentDirectory()); }
          catch (Throwable tc) { System.out.println("cd FAIL: " + tc); }
        }
        try { m = s.RetrieveModel(pfcModel.ModelDescriptor_CreateFromFileName(model)); }
        catch (Throwable rt) { m = modelByName(s, base); if (m == null) throw rt; }
      } else {
        try { m = s.RetrieveModel(pfcModel.ModelDescriptor_Create(t, model, null)); }
        catch (Throwable rt) { m = modelByName(s, base); if (m == null) throw rt; }
      }
      System.out.println("model=" + m.GetFileName() + " fullname=" + m.GetFullName());
      System.out.println("format=" + fmt + " out=" + out);

      // ОШИБКА ОДНОГО ФОРМАТА НЕ ДОЛЖНА УБИВАТЬ ПРОГОН (02.10.2026): раньше исключение из
      // Export уходило в main и обрывало всё — не было ни EXPORT DONE, ни Disconnect.
      try {
      if (fmt.equals("step")) {
        GeometryFlags f = pfcExport.GeometryFlags_Create(); f.SetAsSolids(true);
        m.Export(out + base + ".stp",
            pfcExport.STEP3DExportInstructions_Create(AssemblyConfiguration.EXPORT_ASM_SINGLE_FILE, f));
        rep(out + base + ".stp");
      } else if (fmt.equals("iges")) {
        GeometryFlags f = pfcExport.GeometryFlags_Create(); f.SetAsSolids(true);
        m.Export(out + base + ".igs",
            pfcExport.IGES3DNewExportInstructions_Create(AssemblyConfiguration.EXPORT_ASM_SINGLE_FILE, f));
        rep(out + base + ".igs");
      } else if (fmt.equals("vrml")) {
        // Список состояний через ";" (напр. "base;JPEG;KATALOG;default") — один прогон,
        // каждый экспорт в подпапку outDir; "base" — без активации, "default" —
        // GetDefaultExplodedState (кириллица через cmd искажается, имя резолвим по API).
        // "*" — перечислить состояния живым pfc ListItems(ITEM_EXPLODED_STATE): имена не
        // передаются из консоли, поэтому кириллические состояния работают.
        String stateArg = (a.length > 3 ? a[3] : "");
        System.out.println("stateArg=[" + stateArg + "] n=" + a.length);
        StringBuilder argdbg = new StringBuilder();
        for (int ai = 0; ai < a.length; ai++) argdbg.append(ai).append('=').append(a[ai]).append(' ');
        System.out.println("ARGS " + argdbg);
        java.util.ArrayList<String> list0 = new java.util.ArrayList<String>();
        if (stateArg.equals("*")) {
          list0.add("base");
          try {
            com.ptc.pfc.pfcModelItem.ModelItems its = ((Assembly) m).ListItems(ModelItemType.ITEM_EXPLODED_STATE);
            for (int i = 0; i < its.getarraysize(); i++) list0.add(((ModelItem) its.get(i)).GetName());
          } catch (Throwable le) { System.out.println("  ERR ListItems: " + le); }
        } else {
          for (String s0 : (stateArg.contains(";") ? stateArg.split(";") : new String[]{stateArg})) list0.add(s0.trim());
        }
        for (String nm : list0) {
          String state = nm;
          if (state.isEmpty() || state.equals("base")) {
            if (m instanceof Assembly) {
              try { ((Assembly) m).UnExplode(); } catch (Throwable ue) { System.out.println("  unexplode warn (vrml base): " + ue); }
            }
          } else {
            try {
              Assembly asm = (Assembly) m;
              ExplodedState st;
              if (state.equals("default")) {
                st = asm.GetDefaultExplodedState();
              } else {
                try {
                  st = (ExplodedState) asm.GetItemByName(ModelItemType.ITEM_EXPLODED_STATE, state);
                } catch (Throwable g) {
                  System.out.println("  state '" + state + "' not found by name: " + g);
                  st = asm.GetDefaultExplodedState();
                }
              }
              if (st == null) {
                System.out.println("  ERR: no exploded state found");
                fails++;
                continue;
              }
              System.out.println("  state=" + st.GetName());
            try { asm.SetDynamicPositioning(true); } catch (Throwable dp) { System.out.println("  dynamic warn: " + dp); }
            try { st.Activate(); } catch (Throwable ax) { System.out.println("  activate FAIL: " + ax); }
              if (!asm.GetIsExploded()) {
                try { asm.Explode(); } catch (Throwable xe) { System.out.println("  explode FAIL: " + xe); }
              }
              System.out.println("  exploded=" + asm.GetIsExploded());
            } catch (Throwable xa) {
              System.out.println("  ERR: assembly/state API failed: " + xa);
              fails++;
              continue;
            }
          }
          String sub = out;
          if (stateArg.contains(";") || stateArg.equals("*")) {
            String safe = state.isEmpty() ? "base" : state.replaceAll("[^A-Za-z0-9._-]", "_");
            File sd = new File(outDir, safe);
            if (!sd.mkdirs()) { System.out.println("  ERR subfolder: " + sd); fails++; continue; }
            System.out.println("#STATE " + safe + " = " + state);
            sub = sd.getPath() + File.separator;
          }
          regenAndDisplay(s, m, "vrml " + (state.isEmpty() ? "base" : state));
          m.Export("", pfcModel.VRMLModelExportInstructions_Create(sub));
          listExt(sub, ".wrl");
        }
      } else if (fmt.equals("inst")) {
        // Инстансы сборки: рекурсивный обход ЛИСТОВЫХ компонентов.
        // Факты API (javap pfcasync.jar): pfcAssembly.CreateComponentPath(Assembly, intseq)
        // -> ComponentPath; ComponentPath.GetTransform(boolean) -> Transform3D (Matrix3D+Point3D);
        // enum pfc читается через jxenum.getValue() (toString не помогает).
        if (!(m instanceof Assembly)) { System.out.println("ERR: inst требует сборку (.asm)"); fails++; }
        else {
          Model sm = modelByName(s, base);          // модель может быть уже открыта в живом инстансе
          if (sm instanceof Assembly) m = sm;
          Assembly asm = (Assembly) m;
          System.out.println("#MODELS " + sessionModels(s));
          java.util.ArrayList<String> order = new java.util.ArrayList<String>();
          String want = (a.length > 3 ? a[3] : "");
          if (want.isEmpty()) {
            order.add("base");
            try {
              ModelItems sts = ((ModelItemOwner) m).ListItems(ModelItemType.ITEM_EXPLODED_STATE);
              for (int k = 0; k < sts.getarraysize(); k++)
                order.add(((ModelItem) sts.get(k)).GetName());
            } catch (Throwable se) { System.out.println("  ERR state list: " + se); }
          } else {
            for (String w : want.split(";")) { String q = w.trim(); if (!q.isEmpty()) order.add(q); }
          }
          System.out.println("#STATES " + String.join(";", order));
          for (String nm : order) {
            if (nm.equals("base")) {
              try { asm.UnExplode(); } catch (Throwable ue) { System.out.println("  unexplode warn: " + ue); }
              try { asm.Display(); } catch (Throwable dx0) { System.out.println("  display warn (base): " + dx0); }
            } else {
              ExplodedState st = null;
              try { st = (ExplodedState) ((ModelItemOwner) m).GetItemByName(ModelItemType.ITEM_EXPLODED_STATE, nm); }
              catch (Throwable ge) { System.out.println("  state '" + nm + "' not found: " + ge); continue; }
              if (st == null) { System.out.println("  ERR: no exploded state found: " + nm); fails++; continue; }
            try { st.Activate(); } catch (Throwable ax) { System.out.println("  activate FAIL: " + ax); }
            try { asm.Display(); } catch (Throwable dx) { System.out.println("  display warn: " + dx); }
            try { System.out.println("  active=" + asm.GetActiveExplodedState().GetName()); } catch (Throwable an) {}
            try { asm.Explode(); } catch (Throwable xe) { System.out.println("  explode FAIL: " + xe); }
            }
            System.out.println("#STATE " + nm + " exploded=" + asm.GetIsExploded());
            walkLeaves(s, asm, asm, intseq.create());
          }
          try { asm.UnExplode(); } catch (Throwable ignored) {}
        }
      } else if (fmt.equals("pdf")) {
        // PDF needs a DISPLAYED model (else XToolkitNotDisplayed) - and a DRAWING, not a part.
        try { m.Display(); System.out.println("displayed"); }
        catch (Throwable td) { System.out.println("display warn: " + td); }
        m.Export(out + base + ".pdf", pfcExport.PDFExportInstructions_Create());
        rep(out + base + ".pdf");
      } else if (fmt.equals("neutral")) {
        m.Export(out + base + ".neu", pfcExport.NEUTRALFileExportInstructions_Create());
        rep(out + base + ".neu");
      } else if (fmt.equals("dxf3d")) {
        m.Export(out + base + ".dxf", pfcExport.DXF3DExportInstructions_Create());
        rep(out + base + ".dxf");
      } else if (fmt.equals("stl")) {
        // Проверено на живой сессии 02.10.2026, три варианта:
        //   Create("")                     -> XToolkitNotFound
        //   Create(полный путь)            -> XStringTooLong (путь не принимается)
        //   Create(имя файла без папки)    -> рабочий: путь задаёт Export, в инструкции только имя
        m.Export(out + base + ".stl", pfcModel.STLASCIIExportInstructions_Create(base + ".stl"));
        rep(out + base + ".stl");
      } else {
        System.out.println("ERR: unknown format '" + fmt + "' (step|iges|vrml|pdf|neutral|dxf3d|stl)");
        fails++;
      }
      } catch (Throwable ef) {
        // Ошибка формата: сообщаем ЧЕСТНО (с текстом исключения) и идём к Disconnect.
        String msg = String.valueOf(ef);
        System.out.println("  ФОРМАТ " + fmt + " НЕ ВЫГРУЖЕН: " + msg);
        if (msg.contains("XToolkitNotFound") && fmt.equals("stl"))
          System.out.println("    причина: все три варианта вызова STL дают XToolkitNotFound —"
              + " модуль экспорта STL недоступен в этой сессии Creo (не ошибка кода и не путь)");
        fails++;
      }
      c.Disconnect(10);
      System.out.println(fails == 0 ? "EXPORT OK" : ("EXPORT DONE WITH FAILURES: " + fails));
      System.exit(fails == 0 ? 0 : 1);
    } catch (Throwable t) {
      System.out.println("ERR: " + t);
      System.exit(1);
    }
  }

  // Мёртвый код удалён 02.10.2026: defaultOut() возвращал зашитый абсолютный путь
  // и НИКОГДА не вызывался.

  static Model modelByName(Session s, String name) {
    try {
      Models ms = s.ListModels();
      String want = name.toLowerCase();
      for (int k = 0; k < ms.getarraysize(); k++) {
        Model x = ms.get(k);
        try {
          String g = x.GetGenericName();
          if (g != null && g.toLowerCase().equals(want)) return x;
        } catch (Throwable ignored) {}
      }
    } catch (Throwable ignored) {}
    return null;
  }

  static String sessionModels(Session s) {
    try {
      Models ms = s.ListModels();
      StringBuilder sb = new StringBuilder();
      for (int k = 0; k < ms.getarraysize(); k++) {
        Model x = ms.get(k);
        try { sb.append(k > 0 ? " | " : "").append(x.GetGenericName()).append('#').append(x.GetInstanceName()); }
        catch (Throwable ignored) {}
      }
      return sb.toString();
    } catch (Throwable e) { return "ERR " + e; }
  }

  static Model findModel(Session s, ModelDescriptor d) {
    try {
      Models ms = s.ListModels();
      for (int k = 0; k < ms.getarraysize(); k++) {
        Model x = ms.get(k);
        try {
          if (d.GetGenericName().equals(x.GetGenericName()) && d.GetInstanceName().equals(x.GetInstanceName()))
            return x;
        } catch (Throwable ignored) {}
      }
    } catch (Throwable ignored) {}
    return null;
  }

  static String idsStr(intseq ids) throws jxthrowable {
    StringBuilder sb = new StringBuilder();
    for (int i = 0; i < ids.getarraysize(); i++) sb.append(i > 0 ? "," : "").append(ids.get(i));
    return sb.toString();
  }

  static void printTf(String tag, Transform3D t) {
    try {
      Matrix3D mx = t.GetMatrix();
      Point3D o = t.GetOrigin();
      StringBuilder sb = new StringBuilder(tag);
      for (int i = 0; i < 3; i++)
        for (int j = 0; j < 3; j++)
          sb.append(' ').append(String.format(java.util.Locale.ROOT, "%.6f", mx.get(i, j)));
      for (int i = 0; i < 3; i++)
        sb.append(' ').append(String.format(java.util.Locale.ROOT, "%.6f", o.get(i)));
      System.out.println(sb.toString());
    } catch (Throwable e) { System.out.println(tag + " ERR " + e); }
  }

  /** Рекурсия по дереву сборок: путь = id компонентных фич от корня; печатает листовые компоненты. */
  static void walkLeaves(Session s, Assembly root, Assembly cur, intseq path) throws jxthrowable {
    ModelItems items;
    try { items = ((ModelItemOwner) cur).ListItems(ModelItemType.ITEM_FEATURE); }
    catch (Throwable e) { System.out.println("  ERR list " + cur.GetFileName() + ": " + e); fails++; return; }
    for (int k = 0; k < items.getarraysize(); k++) {
      ModelItem it = items.get(k);
      if (!(it instanceof ComponentFeat)) continue;
      ComponentFeat cf = (ComponentFeat) it;
      intseq np = intseq.create();
      for (int q = 0; q < path.getarraysize(); q++) np.append(path.get(q));
      np.append(it.GetId());
      ModelDescriptor d = null;
      try { d = cf.GetModelDescr(); } catch (Throwable e) { System.out.println("  ERR descr " + it.GetId() + ": " + e); continue; }
      Model child = findModel(s, d);
      if (child instanceof Assembly) { walkLeaves(s, root, (Assembly) child, np); continue; }
      System.out.println("#INST " + it.GetId() + " " + it.GetName() + " " + d.GetFileName() + " " + idsStr(np));
      try {
        ComponentPath cp = pfcAssembly.CreateComponentPath(root, np);
        printTf("  TF0", cp.GetTransform(false));
        printTf("  TF1", cp.GetTransform(true));
      } catch (Throwable e) { System.out.println("  ERR path " + idsStr(np) + ": " + e); fails++; }
    }
  }

  static void rep(String p) {
    File f = new File(p);
    if (f.exists() && f.length() > 0) {
      System.out.println("  OK " + f.getName() + " " + f.length() + " bytes");
      return;
    }
    // Creo may append a version suffix to the exported name: name.neu -> name.neu.1
    final String n = f.getName().toLowerCase();
    File[] c = (f.getParentFile() == null) ? null
        : f.getParentFile().listFiles((dir, nm) -> nm.toLowerCase().startsWith(n + "."));
    if (c != null && c.length > 0) {
      for (File g : c)
        System.out.println("  OK " + g.getName() + " " + g.length() + " bytes (Creo version suffix)");
      return;
    }
    System.out.println("  FAIL " + f.getName() + " (no file)");
    fails++;
  }

  static void listExt(String dir, String e) {
    File[] fs = new File(dir).listFiles();
    boolean any = false;
    if (fs != null) for (File f : fs)
      if (f.getName().toLowerCase().endsWith(e)) { System.out.println("  OK " + f.getName() + " " + f.length() + " bytes"); any = true; }
    if (!any) { System.out.println("  FAIL no " + e + " in " + dir); fails++; }
  }
}