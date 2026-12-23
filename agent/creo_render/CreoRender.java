import com.ptc.cipjava.*;
import com.ptc.pfc.pfcSession.*;
import com.ptc.pfc.pfcModel.*;
import com.ptc.pfc.pfcAsyncConnection.*;
import com.ptc.pfc.pfcWindow.*;
import com.ptc.pfc.pfcBase.*;
import com.ptc.pfc.pfcAssembly.*;
import java.io.File;

/**
 * CREO RENDER (J-Link): растровый рендер модели из ЖИВОГО графического Creo.
 * PNG/альфы в API нет (SKILL_creo_jlink_raster_render.md §1): пишем TIFF @600 DPI,
 * постобработка Pillow ключит белый фон в альфу (render_post.py).
 *
 * usage: CreoRender <model> <outDir> [base|exploded|both] [W] [H]
 *   model  — имя как видит Creo без суффикса версии (…\123-4.asm) или полный путь
 *   outDir — папка результата (<base>-jpeg1.tif собранный, <base>-jpeg2.tif разнесённый)
 *   W,H    — дюймы холста (по умолчанию 1.5667 = 940 px при 600 DPI)
 * Требует GUI-сеанс Creo (не -g:no_graphics) и активный J-Link (-i:rpc_input).
 */
public class CreoRender {
  static void log(String s) { System.out.println(s); }

  public static void main(String[] a) {
    if (a.length < 2) {
      log("usage: CreoRender <model> <outDir> [base|exploded|both] [W_in] [H_in]");
      System.exit(2);
    }
    String model = a[0];
    File outDir = new File(a[1]);
    String mode = a.length > 2 ? a[2] : "both";
    double W = a.length > 3 ? Double.parseDouble(a[3]) : 1880.0 / 600.0;
    double H = a.length > 4 ? Double.parseDouble(a[4]) : 1880.0 / 600.0;
    if (!outDir.isDirectory() && !outDir.mkdirs()) { log("ERR: outDir " + outDir); System.exit(2); }
    String out = outDir.getPath() + File.separator;
    String fname = new File(model).getName();
    String base = fname.replaceAll("(?i)\\.(prt|asm|drw)$", "");
    String ext = fname.replaceAll("(?i)^.*\\.", "").toLowerCase();
    int fails = 0;
    try {
      System.loadLibrary("pfcasyncmt");
      AsyncConnection c = pfcAsyncConnection.AsyncConnection_Connect(null, null, null, 60);
      Session s = c.GetSession();
      log("cwd=" + s.GetCurrentDirectory());
      String cfgFile = System.getenv("CREO_CFG");
      if (cfgFile != null && !cfgFile.trim().isEmpty()) {
        try { s.LoadConfigFile(cfgFile); log("cfgfile loaded: " + cfgFile); }
        catch (Throwable ce) { log("cfgfile FAIL: " + ce); }
        try { log("shade_with now = " + s.GetConfigOption("shade_with")); log("display now = " + s.GetConfigOption("display")); } catch (Throwable ge) { }
      }
      // Закраска + скрытые аннотации/оси/плоскости (слово владельца 22.12.2026).
      // display НЕ переопределяем, если не задан CREO_DISPLAY: стиль может прийти из config.pro при старте Creo.
      String dispOpt = System.getenv("CREO_DISPLAY");
      if (dispOpt == null || dispOpt.trim().isEmpty()) dispOpt = "shadewithedges";
      java.util.ArrayList<String[]> cfgL = new java.util.ArrayList<String[]>();
      if (dispOpt != null && !dispOpt.trim().isEmpty()) cfgL.add(new String[]{"display", dispOpt});
      String[][] tail = {
        {"shade_quality", "10"},
        {"display_annotations", "no"},
        {"display_notes", "no"},
        {"display_axes", "no"},
        {"display_planes", "no"},
        {"display_points", "no"},
        {"display_cos", "no"},
        {"datum_display", "no"}
      };
      for (String[] kv : tail) cfgL.add(kv);
      for (String[] kv : cfgL) {
        try { s.SetConfigOption(kv[0], kv[1]); log("cfg " + kv[0] + "=" + kv[1]); }
        catch (Throwable ce) { log("cfg " + kv[0] + " warn: " + ce); }
      }
      ModelType t = ext.equals("asm") ? ModelType.MDL_ASSEMBLY
                  : (ext.equals("drw") ? ModelType.MDL_DRAWING : ModelType.MDL_PART);
      Model m = null;
      if (model.indexOf('\\') >= 0 || model.indexOf('/') >= 0) {
        File mf = new File(model);
        String pdir = mf.getParent();
        if (pdir != null && new File(pdir).isDirectory()) {
          try { s.ChangeDirectory(pdir); log("cd=" + s.GetCurrentDirectory()); }
          catch (Throwable tc) { log("cd FAIL: " + tc); }
        }
        m = s.RetrieveModel(pfcModel.ModelDescriptor_CreateFromFileName(model));
      } else {
        m = s.RetrieveModel(pfcModel.ModelDescriptor_Create(t, model, null));
      }
      log("model=" + m.GetFileName() + " fullname=" + m.GetFullName());
      // ВАРИАНТ A: вид применяем ДО Display — ListViews доступен на неотображённой модели (замер 22.12.2026)
      try {
        String[] pref0 = {"JPEG", "KATALOG", "DEFAULT"};
        com.ptc.pfc.pfcView.ViewOwner vo0 = (com.ptc.pfc.pfcView.ViewOwner) m;
        try { vo0.GetCurrentViewTransform(); vo0.GetCurrentView(); log("viewctx ok"); } catch (Throwable ce) { log("viewctx warn: " + ce); }
        com.ptc.pfc.pfcView.Views all0 = vo0.ListViews();
        boolean ok0 = false;
        for (String nm : pref0) {
          for (int i = 0; i < all0.getarraysize(); i++) {
            com.ptc.pfc.pfcView.View v = all0.get(i);
            String vn = "";
            try { vn = v.GetName(); } catch (Throwable e) { continue; }
            if (vn != null && vn.trim().equalsIgnoreCase(nm)) {
              com.ptc.pfc.pfcBase.Transform3D tf = v.GetTransform();
              // Сохранённый вид хранит масштаб (напр. 1.235) — SetCurrentViewTransform требует ортонормальную матрицу.
              try {
                com.ptc.pfc.pfcBase.Matrix3D mx = tf.GetMatrix();
                double sc = Math.sqrt(mx.get(0, 0) * mx.get(0, 0) + mx.get(1, 0) * mx.get(1, 0) + mx.get(2, 0) * mx.get(2, 0));
                if (sc > 0.0001 && Math.abs(sc - 1.0) > 0.0001) {
                  com.ptc.pfc.pfcBase.Matrix3D m2 = com.ptc.pfc.pfcBase.Matrix3D.create();
                  for (int r = 0; r < 3; r++) {
                    for (int col = 0; col < 3; col++) {
                      m2.set(r, col, mx.get(r, col) / sc);
                    }
                    m2.set(r, 3, 0.0);
                  }
                  for (int col = 0; col < 4; col++) { m2.set(3, col, mx.get(3, col)); }
                  m2.set(3, 3, 1.0);
                  tf = com.ptc.pfc.pfcBase.pfcBase.Transform3D_Create(m2);
                }
              } catch (Throwable ne) { log("view norm warn: " + ne); }
              vo0.SetCurrentViewTransform(tf);
              log("view=" + vn);
              ok0 = true;
              break;
            }
          }
          if (ok0) break;
        }
        if (!ok0) log("view=не найдено (остаётся текущая камера)");
      } catch (Throwable ve) { log("VIEWPRE FAIL: " + ve); }
      try { m.Display(); log("display ok"); } catch (Throwable de) { log("DISPLAY FAIL: " + de); }
      String macro = System.getenv("CREO_MACRO");
      if (macro == null || macro.trim().isEmpty()) macro = "~ Command `ProCmdEnvShadedEdges` 1;";
      if (macro != null && macro.trim().equalsIgnoreCase("none")) macro = null;
      if (macro != null && !macro.trim().isEmpty()) {
        try { s.RunMacro(macro); log("macro ok: " + macro); Thread.sleep(800); }
        catch (Throwable me) { log("MACRO FAIL: " + me); }
      }
      try { s.FlushCurrentWindow(); } catch (Throwable fe) { log("flush warn: " + fe); }
      Window win = s.GetCurrentWindow();
      try {
        Window mw = s.GetModelWindow(m);
        if (mw != null) { s.SetCurrentWindow(mw); win = mw; }
        if (win != null) { try { win.Activate(); } catch (Throwable ae) { log("activate warn: " + ae); } win.Refresh(); }
      } catch (Throwable we) { log("window ctx warn: " + we); }
      log("window=" + (win == null ? "null" : (win.GetId() + " " + win.GetWidth() + "x" + win.GetHeight())));
      // ВАРИАНТ A (слово владельца 22.12.2026): сохранённый вид JPEG -> KATALOG -> DEFAULT.
      try {
        String[] pref = {"JPEG", "KATALOG", "DEFAULT"};
        com.ptc.pfc.pfcView.ViewOwner vo = (com.ptc.pfc.pfcView.ViewOwner) m;
        com.ptc.pfc.pfcView.Views all = vo.ListViews();
        boolean applied = false;
        for (String nm : pref) {
          for (int i = 0; i < all.getarraysize(); i++) {
            com.ptc.pfc.pfcView.View v = all.get(i);
            String vn = "";
            try { vn = v.GetName(); } catch (Throwable e) { continue; }
            if (vn != null && vn.trim().equalsIgnoreCase(nm)) {
              vo.SetCurrentViewTransform(v.GetTransform());
              log("view=" + vn);
              applied = true;
              break;
            }
          }
          if (applied) break;
        }
        if (!applied) log("view=не найдено (остаётся текущая камера)");
        try { s.FlushCurrentWindow(); } catch (Throwable fe) { log("flush warn: " + fe); }
        win = s.GetCurrentWindow();
      } catch (Throwable ve) { log("VIEW FAIL: " + ve); }
      // опционально: разворот вида канонически (аргументы 6 и 7: ось X|Y|Z и угол в градусах)
      if (a.length > 6) {
        try {
          String ax = a[5].toUpperCase();
          double deg = Double.parseDouble(a[6]);
          CoordAxis axis = ax.equals("X") ? CoordAxis.COORD_AXIS_X
                          : ax.equals("Y") ? CoordAxis.COORD_AXIS_Y : CoordAxis.COORD_AXIS_Z;
          ((com.ptc.pfc.pfcView.ViewOwner) m).CurrentViewRotate(axis, deg);
          log("rotated " + ax + " by " + deg + " deg");
          try { s.FlushCurrentWindow(); } catch (Throwable fe) { log("flush warn: " + fe); }
          win = s.GetCurrentWindow();
        } catch (Throwable re) { log("ROTATE FAIL: " + re); }
      }

      // Слои: скрытые/blank по умолчанию оставляем скрытыми (аннотации не должны попадать в кадр).
      try {
        com.ptc.pfc.pfcModelItem.ModelItems lys = m.ListItems(com.ptc.pfc.pfcModelItem.ModelItemType.ITEM_LAYER);
        int hid = 0;
        for (int i = 0; i < lys.getarraysize(); i++) {
          com.ptc.pfc.pfcLayer.Layer ly = (com.ptc.pfc.pfcLayer.Layer) lys.get(i);
          String nm = "?";
          try { nm = ly.GetName(); } catch (Throwable e) { }
          String stt = "?";
          try { stt = String.valueOf(ly.GetStatus().getValue()); } catch (Throwable e) { }
          try {
            int v = ly.GetStatus().getValue();
            if (v == com.ptc.pfc.pfcLayer.DisplayStatus._LAYER_HIDDEN || v == com.ptc.pfc.pfcLayer.DisplayStatus._LAYER_BLANK) {
              ly.SetStatus(com.ptc.pfc.pfcLayer.DisplayStatus.LAYER_HIDDEN);
              hid++;
            }
          } catch (Throwable e) { }
          log("layer[" + i + "] " + nm + " status=" + stt);
        }
        log("layers hidden enforced=" + hid);
        try { s.FlushCurrentWindow(); } catch (Throwable fe) { }
      } catch (Throwable le) { log("LAYERS warn: " + le); }

      boolean isAsm = m instanceof com.ptc.pfc.pfcAssembly.Assembly;
      if (!isAsm) {
        fails += render(s, win, out + base + "-jpeg1.tif", W, H) ? 0 : 1;
      } else {
        Assembly asm = (Assembly) m;
        if (mode.equals("base") || mode.equals("both")) {
          try { asm.UnExplode(); log("unexplode ok"); } catch (Throwable ue) { log("unexplode warn: " + ue); }
          try { s.RunMacro("~ Command `ProCmdViewRefit`;"); Thread.sleep(500); } catch (Throwable fe) { log("refit warn: " + fe); }
          try { com.ptc.pfc.pfcWindow.Window w2 = s.GetCurrentWindow(); com.ptc.pfc.pfcBase.ScreenTransform stx = w2.GetScreenTransform(); stx.SetPanX(0.0); stx.SetPanY(0.0); stx.SetZoom(1.0); w2.SetScreenTransform(stx); w2.Repaint(); log("screen reset"); } catch (Throwable se2) { log("screen warn: " + se2); }
          fails += render(s, win, out + base + "-jpeg1.tif", W, H) ? 0 : 1;
        }
        if (mode.equals("exploded") || mode.equals("both")) {
          boolean stOk = false;
          String wantState = System.getenv("CREO_STATE");
          try {
            com.ptc.pfc.pfcModelItem.ModelItems sts = m.ListItems(com.ptc.pfc.pfcModelItem.ModelItemType.ITEM_EXPLODED_STATE);
            for (int i = 0; i < sts.getarraysize(); i++) {
              com.ptc.pfc.pfcAssembly.ExplodedState st = (com.ptc.pfc.pfcAssembly.ExplodedState) sts.get(i);
              String sn = "";
              try { sn = st.GetName(); } catch (Throwable e) { continue; }
              boolean want = (wantState != null && !wantState.trim().isEmpty()) ? sn.equalsIgnoreCase(wantState)
                            : (sn.equalsIgnoreCase("R1") || sn.equalsIgnoreCase("RAZN"));
              if (want) { st.Activate(); log("state=" + sn); stOk = true; break; }
            }
          } catch (Throwable se) { log("state warn: " + se); }
          if (!stOk) { try { asm.Explode(); log("explode ok"); } catch (Throwable ee) { log("explode warn: " + ee); } }
          try { s.RunMacro("~ Command `ProCmdViewRefit`;"); Thread.sleep(500); } catch (Throwable fe) { log("refit warn: " + fe); }
          try { com.ptc.pfc.pfcWindow.Window w2 = s.GetCurrentWindow(); com.ptc.pfc.pfcBase.ScreenTransform stx = w2.GetScreenTransform(); stx.SetPanX(0.0); stx.SetPanY(0.0); stx.SetZoom(1.0); w2.SetScreenTransform(stx); w2.Repaint(); log("screen reset"); } catch (Throwable se2) { log("screen warn: " + se2); }
          fails += render(s, win, out + base + "-jpeg2.tif", W, H) ? 0 : 1;
        }
      }
      try { c.Disconnect(10); } catch (Throwable de) { log("disconnect warn: " + de); }
    } catch (Throwable e) {
      log("ERR: " + e);
      System.exit(1);
    }
    log(fails == 0 ? "RENDER OK" : ("RENDER FAILS=" + fails));
    System.exit(fails == 0 ? 0 : 1);
  }

  static boolean render(Session s, Window win, String path, double W, double H) {
    try {
      // Дока CREO13: TIFFImageExportInstructions_Create(double ImageWidth, double ImageHeight) — ПОРЯДОК (W,H), единицы — ДЮЙМЫ.
      RasterImageExportInstructions ins = pfcWindow.TIFFImageExportInstructions_Create(W, H);
      try { ins.SetDotsPerInch(DotsPerInch.RASTERDPI_600); } catch (Throwable e) { log("  dpi warn: " + e); }
      try { ins.SetImageDepth(RasterDepth.RASTERDEPTH_24); } catch (Throwable e) { log("  depth warn: " + e); }
      try { ins.SetImageWidth(W); ins.SetImageHeight(H); } catch (Throwable e) { log("  size warn: " + e); }
      if (win != null) { win.ExportRasterImage(path, ins); } else { s.ExportCurrentRasterImage(path, ins); }
      if (System.getenv("CREO_LINES") != null) {
        try {
          String back = System.getenv("CREO_DISPLAY");
          if (back == null || back.trim().isEmpty()) back = "shade";
          s.SetConfigOption("display", "HIDDENLINE");
          try { s.FlushCurrentWindow(); } catch (Throwable fe) { }
          String lp = path.replace(".tif", "-lines.tif");
          if (win != null) { win.ExportRasterImage(lp, ins); } else { s.ExportCurrentRasterImage(lp, ins); }
          s.SetConfigOption("display", back);
          try { s.FlushCurrentWindow(); } catch (Throwable fe) { }
          log("  OK lines " + new File(lp).getName() + " " + new File(lp).length());
        } catch (Throwable le) { log("  lines FAIL: " + le); }
      }
      File f = new File(path);
      log("  OK " + f.getName() + " " + f.length() + " bytes");
      return f.length() > 0;
    } catch (Throwable e) {
      log("  RASTER FAIL " + path + ": " + e);
      return false;
    }
  }
}
