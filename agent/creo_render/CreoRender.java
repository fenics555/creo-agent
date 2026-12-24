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
    // CREO_MODEL: имя модели через env (кириллица не попадает в аргументы консоли), перекрывает a[0].
    String envModel = System.getenv("CREO_MODEL");
    if (envModel != null && !envModel.trim().isEmpty()) model = envModel.trim();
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
        {"enable_ambient_occlusion", "yes"},
        {"display_annotations", "no"},
        {"display_notes", "no"},
        {"display_axes", "no"},
        {"display_planes", "no"},
        {"display_points", "no"},
        {"display_cos", "no"},
        {"datum_display", "no"},
        {"clip_always", "no"}
      };
      for (String[] kv : tail) cfgL.add(kv);
      for (String[] kv : cfgL) {
        try { s.SetConfigOption(kv[0], kv[1]); log("cfg " + kv[0] + "=" + kv[1]); }
        catch (Throwable ce) { log("cfg " + kv[0] + " warn: " + ce); }
      }
      ModelType t = ext.equals("asm") ? ModelType.MDL_ASSEMBLY
                  : (ext.equals("drw") ? ModelType.MDL_DRAWING : ModelType.MDL_PART);
      Model m = null;
      // CREO_MODEL_DIR: рабочая папка через env (кириллица не попадает в аргументы консоли).
      String envDir = System.getenv("CREO_MODEL_DIR");
      if (envDir != null && !envDir.trim().isEmpty()) {
        try { s.ChangeDirectory(envDir); log("cd(env)=" + s.GetCurrentDirectory()); }
        catch (Throwable tc) { log("cd(env) FAIL: " + tc); }
      }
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
      try {
        if (m instanceof com.ptc.pfc.pfcSolid.Solid) {
          com.ptc.pfc.pfcBase.Outline3D ol = ((com.ptc.pfc.pfcSolid.Solid) m).GetGeomOutline();
          if (ol != null) {
            com.ptc.pfc.pfcBase.Point3D p0 = ol.get(0), p1 = ol.get(1);
            double dx = p1.get(0) - p0.get(0), dy = p1.get(1) - p0.get(1), dz = p1.get(2) - p0.get(2);
            log("bbox(api) dx=" + dx + " dy=" + dy + " dz=" + dz
              + " center=(" + ((p0.get(0) + p1.get(0)) / 2) + "," + ((p0.get(1) + p1.get(1)) / 2) + "," + ((p0.get(2) + p1.get(2)) / 2) + ")"
              + " aspect=" + (Math.max(dx, Math.max(dy, dz)) / Math.max(0.001, Math.min(dx, Math.min(dy, dz)))));
          }
        }
      } catch (Throwable be) { log("bbox(api) warn: " + be); }
      try {
        double[] pb0 = projectedBounds(m);
        if (pb0 != null) log("proj Eu=" + pb0[0] + " Ev=" + pb0[1] + " cu=" + pb0[2] + " cv=" + pb0[3] + " wmin=" + pb0[4] + " wmax=" + pb0[5]);
      } catch (Throwable pe0) { log("proj warn: " + pe0); 
      try {
        if ("on".equalsIgnoreCase(System.getenv("CREO_CENTER")) && m instanceof com.ptc.pfc.pfcSolid.Solid && m instanceof com.ptc.pfc.pfcView.ViewOwner) {
          com.ptc.pfc.pfcBase.Outline3D olc = ((com.ptc.pfc.pfcSolid.Solid) m).GetGeomOutline();
          com.ptc.pfc.pfcBase.Point3D c0 = olc.get(0), c1 = olc.get(1);
          com.ptc.pfc.pfcBase.Point3D ctr = com.ptc.pfc.pfcBase.Point3D.create();
          ctr.set(0, (c0.get(0) + c1.get(0)) / 2.0);
          ctr.set(1, (c0.get(1) + c1.get(1)) / 2.0);
          ctr.set(2, (c0.get(2) + c1.get(2)) / 2.0);
          com.ptc.pfc.pfcBase.Transform3D tv2 = ((com.ptc.pfc.pfcView.ViewOwner) m).GetCurrentViewTransform();
          tv2.SetOrigin(ctr);
          ((com.ptc.pfc.pfcView.ViewOwner) m).SetCurrentViewTransform(tv2);
          try { s.FlushCurrentWindow(); } catch (Throwable fe) { }
          Thread.sleep(300);
          log("center: view target = AABB center (" + ctr.get(0) + "," + ctr.get(1) + "," + ctr.get(2) + ")");
        }
      } catch (Throwable ce) { log("center warn: " + ce); }}
      ensureBaseline(s, m, out);

      try {
        if (m instanceof com.ptc.pfc.pfcView.ViewOwner) {
          com.ptc.pfc.pfcBase.Transform3D tv = ((com.ptc.pfc.pfcView.ViewOwner) m).GetCurrentViewTransform();
          com.ptc.pfc.pfcBase.Vector3D ax = tv.GetXAxis(), ay = tv.GetYAxis(), az = tv.GetZAxis();
          String[] nm = {"X", "Y", "Z"};
          double best = -2; String up = "?";
          for (int k = 0; k < 3; k++) {
            double[] vv = {ax.get(k), ay.get(k), az.get(k)};
            for (int j = 0; j < 3; j++) { if (Math.abs(vv[j]) > best) { best = Math.abs(vv[j]); up = nm[j] + (vv[j] > 0 ? "+" : "-"); } }
          }
          log("view-up(model axis toward screen up)=" + up + " axesX=(" + ax.get(0) + "," + ax.get(1) + "," + ax.get(2) + ") axesY=(" + ay.get(0) + "," + ay.get(1) + "," + ay.get(2) + ") axesZ=(" + az.get(0) + "," + az.get(1) + "," + az.get(2) + ")");
          // Классификация и флаги ориентации (правила R28-R31): compact/axial/plate, END_ON_LONG, PLATE_EDGE_ON.
          try {
            com.ptc.pfc.pfcBase.Outline3D ol2 = ((com.ptc.pfc.pfcSolid.Solid) m).GetGeomOutline();
            com.ptc.pfc.pfcBase.Point3D p0 = ol2.get(0), p1 = ol2.get(1);
            double[] dd = {Math.abs(p1.get(0) - p0.get(0)), Math.abs(p1.get(1) - p0.get(1)), Math.abs(p1.get(2) - p0.get(2))};
            int iL = dd[0] >= dd[1] && dd[0] >= dd[2] ? 0 : (dd[1] >= dd[2] ? 1 : 2);
            double dmax = dd[iL], dmin = Math.min(dd[0], Math.min(dd[1], dd[2]));
            double dmid = dd[0] + dd[1] + dd[2] - dmax - dmin;
            String cls = (dmax / Math.max(1e-6, dmin) < 1.8) ? "compact" : ((dmax >= 1.5 * dmid) ? "axial" : "plate");
            double[] eL = new double[3];
            eL[iL] = Math.signum((iL == 0 ? p1.get(0) - p0.get(0) : iL == 1 ? p1.get(1) - p0.get(1) : p1.get(2) - p0.get(2)));
            double upDot = ay.get(iL) * eL[iL], depth = Math.abs(az.get(iL));
            upDot = Math.abs(ay.get(iL));
            java.util.List<String> fl = new java.util.ArrayList<String>();
            if (depth > 0.85) fl.add("END_ON_LONG");
            if ("plate".equals(cls) && upDot > 0.35) fl.add("PLATE_EDGE_ON");
            if ("axial".equals(cls) && upDot < 0.85) fl.add("AXIAL_NOT_VERTICAL");
            log("orient class=" + cls + " d=(" + dd[0] + "," + dd[1] + "," + dd[2] + ") upDot=" + upDot + " depth=" + depth + " flags=" + fl);
          } catch (Throwable qe) { log("orient warn: " + qe); }
        }
      } catch (Throwable oe) { log("view-up warn: " + oe); }
      boolean simple = !"off".equalsIgnoreCase(System.getenv("CREO_SIMPLE"));
      if (!simple) {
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
      }
      try { m.Display(); log("display ok"); } catch (Throwable de) { log("DISPLAY FAIL: " + de); }
      String macro = System.getenv("CREO_MACRO");
      if (macro == null || macro.trim().isEmpty()) macro = "~ Command ProCmdViewRefit ;";
      if (macro != null && macro.trim().equalsIgnoreCase("none")) macro = null;
      if (macro != null && !macro.trim().isEmpty()) {
        try { s.RunMacro(macro); try { s.FlushCurrentWindow(); } catch (Throwable fe2) { } try { Window wq = s.GetCurrentWindow(); if (wq != null) wq.Repaint(); } catch (Throwable re2) { } Thread.sleep(2000); log("macro ok: " + macro); }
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
      if (!simple) {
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
      }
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
        // Базовая ветка тоже должна заполнять кадр: Refit + сброс панорамы/зума (иначе деталь занимает 1/4 окна).
        try { s.RunMacro("~ Command `ProCmdViewRefit`;"); Thread.sleep(500); } catch (Throwable fe) { log("refit warn: " + fe); }
        try { Window w1 = s.GetCurrentWindow(); com.ptc.pfc.pfcBase.ScreenTransform st = w1.GetScreenTransform(); st.SetPanX(0.0); st.SetPanY(0.0); w1.SetScreenTransform(st); w1.Repaint(); log("pan reset (base), zoom kept"); } catch (Throwable se2) { log("screen warn: " + se2); }
        fitZoom(s, win, out, base); exactFit(s, win, m, out, base); fails += render(s, win, out + base + "-jpeg1.tif", W, H) ? 0 : 1;
      } else {
        Assembly asm = (Assembly) m;
        if (mode.equals("base") || mode.equals("both")) {
          try { asm.UnExplode(); log("unexplode ok"); } catch (Throwable ue) { log("unexplode warn: " + ue); }
          try { s.RunMacro("~ Command `ProCmdViewRefit`;"); Thread.sleep(500); } catch (Throwable fe) { log("refit warn: " + fe); }
          try { com.ptc.pfc.pfcWindow.Window w2 = s.GetCurrentWindow(); com.ptc.pfc.pfcBase.ScreenTransform stx = w2.GetScreenTransform(); double zm = 1.0; try { String zs = System.getenv("CREO_ZOOM"); if (zs != null && !zs.trim().isEmpty()) zm = Double.parseDouble(zs.trim()); } catch (Throwable ze) { } String psEnv = System.getenv("CREO_PAN");
        if (psEnv != null && !psEnv.trim().isEmpty()) {
          try { String[] pv = psEnv.trim().split("[ ,]+"); stx.SetPanX(Double.parseDouble(pv[0])); stx.SetPanY(Double.parseDouble(pv[1])); } catch (Throwable pe) { }
        } if (Math.abs(zm - 1.0) > 0.001) { double zbase = stx.GetZoom(); try { String mc = System.getenv("CREO_MACRO"); if (mc != null && !mc.trim().isEmpty()) zbase = stx.GetZoom(); } catch (Throwable me2) { } try { String bd = System.getenv("CREO_BASELINE_DIR"); if (bd != null) { java.io.File bf = new java.io.File(bd, m.GetFileName().replaceAll("[^A-Za-z0-9._-]", "_") + ".baseline"); if (bf.exists()) { String[] pp = new java.io.BufferedReader(new java.io.FileReader(bf)).readLine().trim().split(" "); zbase = Double.parseDouble(pp[2]); } } } catch (Throwable be) { } stx.SetZoom(zbase * zm); } w2.SetScreenTransform(stx); w2.Repaint(); log("pan reset (zoomBefore=" + stx.GetZoom() + " req=" + zm + " zoomAfter=" + stx.GetZoom() + ")"); } catch (Throwable se2) { log("screen warn: " + se2); }
          fitZoom(s, win, out, base); exactFit(s, win, m, out, base); fails += render(s, win, out + base + "-jpeg1.tif", W, H) ? 0 : 1;
        }
        if (mode.equals("exploded") || mode.equals("both")) {
          // ЭТАП 1 (23.12.2026): артефакт разнесёнки — сброс кадра окна ДО активации состояния.
          // Порядок важен: Clear+Display пересоздаёт окно и сбрасывает exploded-вид, поэтому Activate идёт ПОСЛЕ.
          String rmode = System.getenv("CREO_REDRAW");
          if (rmode == null || rmode.trim().isEmpty()) rmode = "on";
          if (!rmode.trim().equalsIgnoreCase("none")) {
            try {
              String d2 = System.getenv("CREO_DISPLAY");
              if (d2 == null || d2.trim().isEmpty()) d2 = "shadewithedges";
              try { s.SetConfigOption("display", d2); log("redisplay " + d2); } catch (Throwable ce) { log("redisplay warn: " + ce); }
              Window wc = s.GetCurrentWindow();
              if (wc != null) { try { wc.Activate(); } catch (Throwable ae) { } wc.Clear(); }
              m.Display();
              Window wc2 = s.GetCurrentWindow();
              if (wc2 != null) { wc2.Repaint(); win = wc2; }
              try { s.FlushCurrentWindow(); } catch (Throwable fe) { }
              Thread.sleep(1000);
              log("redraw clear+display+repaint ok");
            } catch (Throwable re) { log("redraw warn: " + re); }
          } else { log("redraw skipped (CREO_REDRAW=none)"); }
          boolean stOk = false;
          String wantState = System.getenv("CREO_STATE");
          // По умолчанию (CREO_STATE пуст) — только Explode(): сохранённые состояния у части узлов zero_deltas.
          // Явное имя состояния — активация; CREO_STATE=explode — тоже Explode().
          if (wantState != null && wantState.trim().equalsIgnoreCase("explode")) wantState = null;
          if (!stOk && wantState != null && !wantState.trim().isEmpty()) try {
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
          // Состояние могло активироваться без смещений (zero_deltas): проверяем флаг и добиваем Explode().
          try { if (!asm.GetIsExploded()) { log("isExploded=false -> Explode()"); asm.Explode(); } } catch (Throwable xe) { log("isExploded check warn: " + xe); }
          try {
            String rs = System.getenv("CREO_EXPLODE_ROT");
            double rd = (rs == null || rs.trim().isEmpty()) ? 0.0 : Double.parseDouble(rs.trim());
            if (Math.abs(rd) > 0.1) { ((com.ptc.pfc.pfcView.ViewOwner) m).CurrentViewRotate(CoordAxis.COORD_AXIS_X, rd); Thread.sleep(300); log("explode rot X" + rd); }
          } catch (Throwable rex) { log("explode rot warn: " + rex); }
          String refitMode = System.getenv("CREO_REFIT");
          if (refitMode == null || !refitMode.trim().equalsIgnoreCase("none")) { try { s.RunMacro("~ Command `ProCmdViewRefit`;"); Thread.sleep(500); } catch (Throwable fe) { log("refit warn: " + fe); } } else { log("refit skipped (CREO_REFIT=none)"); }
          try { com.ptc.pfc.pfcWindow.Window w2 = s.GetCurrentWindow(); com.ptc.pfc.pfcBase.ScreenTransform stx = w2.GetScreenTransform(); double zm = 1.0; try { String zs = System.getenv("CREO_ZOOM"); if (zs != null && !zs.trim().isEmpty()) zm = Double.parseDouble(zs.trim()); } catch (Throwable ze) { } String psEnv = System.getenv("CREO_PAN");
        if (psEnv != null && !psEnv.trim().isEmpty()) {
          try { String[] pv = psEnv.trim().split("[ ,]+"); stx.SetPanX(Double.parseDouble(pv[0])); stx.SetPanY(Double.parseDouble(pv[1])); } catch (Throwable pe) { }
        } if (Math.abs(zm - 1.0) > 0.001) { double zbase = stx.GetZoom(); try { String bd = System.getenv("CREO_BASELINE_DIR"); if (bd != null) { java.io.File bf = new java.io.File(bd, m.GetFileName().replaceAll("[^A-Za-z0-9._-]", "_") + ".baseline"); if (bf.exists()) { String[] pp = new java.io.BufferedReader(new java.io.FileReader(bf)).readLine().trim().split(" "); zbase = Double.parseDouble(pp[2]); } } } catch (Throwable be) { } stx.SetZoom(zbase * zm); } w2.SetScreenTransform(stx); w2.Repaint(); log("pan reset (zoomBefore=" + stx.GetZoom() + " req=" + zm + " zoomAfter=" + stx.GetZoom() + ")"); } catch (Throwable se2) { log("screen warn: " + se2); }
          exactFit(s, win, m, out, base); fails += render(s, win, out + base + "-jpeg2.tif", W, H) ? 0 : 1;
          try {
            String rs2 = System.getenv("CREO_EXPLODE_ROT");
            double rd2 = (rs2 == null || rs2.trim().isEmpty()) ? 0.0 : Double.parseDouble(rs2.trim());
            if ("on".equalsIgnoreCase(System.getenv("CREO_ROT_UNDO")) && Math.abs(rd2) > 0.1) { ((com.ptc.pfc.pfcView.ViewOwner) m).CurrentViewRotate(CoordAxis.COORD_AXIS_X, -rd2); Thread.sleep(200); log("explode rot undone"); }
          } catch (Throwable rue) { log("rot undo warn: " + rue); }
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

  // Авто-вписывание: пробный кадр 940, замер габаритов по фону, коррекция зума окна.
  static void fitZoom(Session s, Window win, String outDir, String base) {
    // ОТКЛЮЧЕНО: legacy-фит двигал вид (SetPan 0/SetZoom) без запроса.
    if (!"on".equalsIgnoreCase(System.getenv("CREO_FITZOOM"))) return;
    try {
      String probe = outDir + base + "-probe.png";
      render(s, win, probe, 940.0 / 600.0, 940.0 / 600.0);
      java.awt.image.BufferedImage bi = javax.imageio.ImageIO.read(new java.io.File(probe));
      if (bi == null) { log("fit: probe unreadable"); return; }
      int w = bi.getWidth(), h = bi.getHeight();
      int bg = bi.getRGB(0, 0);
      int br = (bg >> 16) & 255, bgc = (bg >> 8) & 255, bb = bg & 255;
      int minx = w, miny = h, maxx = -1, maxy = -1;
      for (int y = 0; y < h; y += 2) {
        for (int x = 0; x < w; x += 2) {
          int p = bi.getRGB(x, y);
          int r = (p >> 16) & 255, g = (p >> 8) & 255, b = p & 255;
          if ((b - r) < 20) {
            if (x < minx) minx = x; if (x > maxx) maxx = x;
            if (y < miny) miny = y; if (y > maxy) maxy = y;
          }
        }
      }
      if (maxx < 0) { log("fit: empty probe"); return; }
      int bw = maxx - minx + 1, bh = maxy - miny + 1;
      double f = Math.min(0.90 * w / bw, 0.90 * h / bh);
      if (f < 1.02 && f > 0.98) { log("fit: already ok f=" + f); return; }
      Window ww = s.GetCurrentWindow();
      com.ptc.pfc.pfcBase.ScreenTransform st = ww.GetScreenTransform();
      double z = st.GetZoom();
      st.SetZoom(z * f);
      st.SetPanX(0.0); st.SetPanY(0.0);
      ww.SetScreenTransform(st);
      ww.Repaint();
      try { s.FlushCurrentWindow(); } catch (Throwable fe) { }
      Thread.sleep(400);
      log("fit: bbox " + bw + "x" + bh + " f=" + f + " zoom " + z + " -> " + (z * f));
    } catch (Throwable e) { log("fit warn: " + e); }
  }


  static double probeFill(Session s, Window win, String outDir, String base, int[] boxOut) {
    try {
      String probe = outDir + base + "-probe.png";
      if (!render(s, win, probe, 1.5667, 1.5667)) return -1;
      java.awt.image.BufferedImage bi = javax.imageio.ImageIO.read(new java.io.File(probe));
      if (bi == null) return -1;
      int w = bi.getWidth(), h = bi.getHeight();
      int minx = w, miny = h, maxx = -1, maxy = -1;
      for (int y = 0; y < h; y++) {
        // построчная медиана цвета = фон окна (объект занимает <50% строки)
        // фон берём по КРАЯМ строки (объект почти никогда не касается обоих краёв)
        int n = 12;
        int[] rr = new int[2 * n], gg = new int[2 * n], bbb = new int[2 * n];
        for (int x = 0; x < n; x++) {
          int pl = bi.getRGB(x, y), pr = bi.getRGB(w - 1 - x, y);
          rr[x] = (pl >> 16) & 255; gg[x] = (pl >> 8) & 255; bbb[x] = pl & 255;
          rr[n + x] = (pr >> 16) & 255; gg[n + x] = (pr >> 8) & 255; bbb[n + x] = pr & 255;
        }
        java.util.Arrays.sort(rr); java.util.Arrays.sort(gg); java.util.Arrays.sort(bbb);
        double er = rr[n], eg = gg[n], eb = bbb[n];
        for (int x = 0; x < w; x++) {
          int p = bi.getRGB(x, y);
          double dr = ((p >> 16) & 255) - er, dg = ((p >> 8) & 255) - eg, db = (p & 255) - eb;
          if (Math.sqrt(dr * dr + dg * dg + db * db) > 18) {
            if (x < minx) minx = x; if (x > maxx) maxx = x;
            if (y < miny) miny = y; if (y > maxy) maxy = y;
          }
        }
      }
      if (maxx < 0) return -1;
      if (boxOut != null) { boxOut[0] = maxx - minx + 1; boxOut[1] = maxy - miny + 1; boxOut[2] = w; boxOut[3] = h; }
      return Math.min(1.0, Math.max(maxx - minx + 1, maxy - miny + 1) / (double) Math.max(w, h));
    } catch (Throwable e) { log("probe warn: " + e); return -1; }
  }

  static void applyZoom(Session s, Window win, double mult) {
    try {
      com.ptc.pfc.pfcWindow.Window ww = s.GetCurrentWindow();
      com.ptc.pfc.pfcBase.ScreenTransform st = ww.GetScreenTransform();
      st.SetZoom(st.GetZoom() * mult);
      st.SetPanX(0.0); st.SetPanY(0.0);
      ww.SetScreenTransform(st);
      ww.Repaint();
      try { s.FlushCurrentWindow(); } catch (Throwable fe) { }
      Thread.sleep(350);
    } catch (Throwable e) { log("applyZoom warn: " + e); }
  }


  // Baseline вида на модель: один раз фиксируем pan/zoom, дальше применяем АБСОЛЮТНО (без накопления).
  static void ensureBaseline(Session s, Model m, String outDir) {
    try {
      String dir = System.getenv("CREO_BASELINE_DIR");
      if (dir == null || dir.trim().isEmpty()) return;
      java.io.File d = new java.io.File(dir);
      if (!d.exists()) d.mkdirs();
      String name = m.GetFileName().replaceAll("[^A-Za-z0-9._-]", "_") + ".baseline";
      java.io.File f = new java.io.File(d, name);
      double[] v = curView(s);
      if (v == null) return;
      if (f.exists()) {
        String[] p = new java.io.BufferedReader(new java.io.FileReader(f)).readLine().trim().split(" ");
        setView(s, Double.parseDouble(p[0]), Double.parseDouble(p[1]), Double.parseDouble(p[2]));
        log("baseline: restored " + f.getName());
      } else {
        java.io.PrintWriter w = new java.io.PrintWriter(f);
        w.println(v[0] + " " + v[1] + " " + v[2]);
        w.close();
        log("baseline: saved " + f.getName() + " z=" + v[2]);
      }
    } catch (Throwable e) { log("baseline warn: " + e); }
  }

  static double[] probeBox(Session s, Window win, String outDir, String base) {
    try {
      String probe = outDir + base + "-probe.png";
      render(s, win, probe, 1.5667, 1.5667);
      try { Thread.sleep(250); } catch (Throwable te) { }
      if (!render(s, win, probe, 1.5667, 1.5667)) return null;
      java.awt.image.BufferedImage bi = javax.imageio.ImageIO.read(new java.io.File(probe));
      if (bi == null) return null;
      int w = bi.getWidth(), h = bi.getHeight();
      int minx = w, miny = h, maxx = -1, maxy = -1;
      for (int y = 0; y < h; y++) {
        // построчная медиана цвета = фон окна (объект занимает <50% строки)
        // фон берём по КРАЯМ строки (объект почти никогда не касается обоих краёв)
        int n = 12;
        int[] rr = new int[2 * n], gg = new int[2 * n], bbb = new int[2 * n];
        for (int x = 0; x < n; x++) {
          int pl = bi.getRGB(x, y), pr = bi.getRGB(w - 1 - x, y);
          rr[x] = (pl >> 16) & 255; gg[x] = (pl >> 8) & 255; bbb[x] = pl & 255;
          rr[n + x] = (pr >> 16) & 255; gg[n + x] = (pr >> 8) & 255; bbb[n + x] = pr & 255;
        }
        java.util.Arrays.sort(rr); java.util.Arrays.sort(gg); java.util.Arrays.sort(bbb);
        double er = rr[n], eg = gg[n], eb = bbb[n];
        for (int x = 0; x < w; x++) {
          int p = bi.getRGB(x, y);
          double dr = ((p >> 16) & 255) - er, dg = ((p >> 8) & 255) - eg, db = (p & 255) - eb;
          if (Math.sqrt(dr * dr + dg * dg + db * db) > 18) {
            if (x < minx) minx = x; if (x > maxx) maxx = x;
            if (y < miny) miny = y; if (y > maxy) maxy = y;
          }
        }
      }
      if (maxx < 0) return null;
      return new double[]{minx, miny, maxx, maxy, w, h};
    } catch (Throwable e) { log("probe warn: " + e); return null; }
  }

  static double[] curView(Session s) {
    try {
      com.ptc.pfc.pfcWindow.Window ww = s.GetCurrentWindow();
      com.ptc.pfc.pfcBase.ScreenTransform st = ww.GetScreenTransform();
      return new double[]{st.GetPanX(), st.GetPanY(), st.GetZoom()};
    } catch (Throwable e) { return null; }
  }

  static void setView(Session s, double panx, double pany, double zoom) {
    try {
      com.ptc.pfc.pfcWindow.Window ww = s.GetCurrentWindow();
      com.ptc.pfc.pfcBase.ScreenTransform st = ww.GetScreenTransform();
      st.SetPanX(panx); st.SetPanY(pany); st.SetZoom(zoom);
      ww.SetScreenTransform(st);
      ww.Repaint();
      try { s.FlushCurrentWindow(); } catch (Throwable fe) { }
      Thread.sleep(300);
    } catch (Throwable e) { log("setView warn: " + e); }
  }

  // Точный расчёт кадра: 8 углов bbox -> GetCurrentViewTransform -> E_u,E_v,c_u,c_v,wmin.
  static double[] projectedBounds(Model m) {
    try {
      if (!(m instanceof com.ptc.pfc.pfcSolid.Solid)) return null;
      com.ptc.pfc.pfcBase.Outline3D ol = ((com.ptc.pfc.pfcSolid.Solid) m).GetGeomOutline();
      if (ol == null) return null;
      com.ptc.pfc.pfcBase.Point3D p0 = ol.get(0), p1 = ol.get(1);
      com.ptc.pfc.pfcBase.Transform3D tv = ((com.ptc.pfc.pfcView.ViewOwner) m).GetCurrentViewTransform();
      double umin = 1e18, umax = -1e18, vmin = 1e18, vmax = -1e18, wmin = 1e18, wmax = -1e18;
      for (int i = 0; i < 8; i++) {
        com.ptc.pfc.pfcBase.Point3D c = com.ptc.pfc.pfcBase.Point3D.create();
        c.set(0, ((i & 1) == 0 ? p0.get(0) : p1.get(0)));
        c.set(1, ((i & 2) == 0 ? p0.get(1) : p1.get(1)));
        c.set(2, ((i & 4) == 0 ? p0.get(2) : p1.get(2)));
        com.ptc.pfc.pfcBase.Point3D q = tv.TransformPoint(c);
        double u = q.get(0), v = q.get(1), w = q.get(2);
        if (u < umin) umin = u; if (u > umax) umax = u;
        if (v < vmin) vmin = v; if (v > vmax) vmax = v;
        if (w < wmin) wmin = w; if (w > wmax) wmax = w;
      }
      return new double[]{umax - umin, vmax - vmin, (umin + umax) / 2, (vmin + vmax) / 2, wmin, wmax};
    } catch (Throwable e) { log("proj warn: " + e); return null; }
  }

  static void exactFit(Session s, Window win, Model m, String outDir, String base) {
    if ("none".equalsIgnoreCase(System.getenv("CREO_EXFIT"))) return;
    try {
      double[] pb = projectedBounds(m);
      double[] v = curView(s);
      if (pb == null || v == null) { log("exfit: no data"); return; }
      double E = Math.max(pb[0], pb[1]);
      log("exfit: Eu=" + pb[0] + " Ev=" + pb[1] + " E=" + E);
      double[] b0 = probeBox(s, win, outDir, base);
      if (b0 == null) { log("exfit: empty probe"); return; }
      int S = (int) b0[4];
      double target = 0.78 * S;
      double z0 = v[2];
      double[] bA = probeBox(s, win, outDir, base);
      double PA = bA == null ? -1 : Math.max(bA[2] - bA[0], bA[3] - bA[1]);
      setView(s, v[0], v[1], z0 * 1.3);
      double[] bB = probeBox(s, win, outDir, base);
      double PB = bB == null ? -1 : Math.max(bB[2] - bB[0], bB[3] - bB[1]);
      boolean forward = PB > PA;
      log("exfit: PA=" + PA + " PB=" + PB + " forward=" + forward);
      if (PA < 0 || PB < 0) { setView(s, v[0], v[1], z0); return; }
      double zlo = forward ? z0 : z0 * 1.3;
      double zhi = forward ? z0 * 1.3 : z0;
      double z = z0;
      // расширяем верхнюю границу пока P < target
      double Pz = forward ? PB : PA;
      for (int k = 0; k < 4 && Pz < target; k++) {
        zhi = zhi * 1.4;
        setView(s, v[0], v[1], zhi);
        double[] bb = probeBox(s, win, outDir, base);
        Pz = bb == null ? -1 : Math.max(bb[2] - bb[0], bb[3] - bb[1]);
        log("exfit grow z=" + zhi + " P=" + Pz);
        if (Pz < 0) break;
      }
      // бисекция
      for (int it = 0; it < 6; it++) {
        z = (zlo + zhi) / 2.0;
        setView(s, v[0], v[1], z);
        double[] b1 = probeBox(s, win, outDir, base);
        double[] b2 = probeBox(s, win, outDir, base);
        double P1 = b1 == null ? -1 : Math.max(b1[2] - b1[0], b1[3] - b1[1]);
        double P2 = b2 == null ? -1 : Math.max(b2[2] - b2[0], b2[3] - b2[1]);
        double P = (P1 < 0 || P2 < 0) ? Math.max(P1, P2) : (P1 + P2) / 2.0;
        log("exfit bis" + it + " z=" + z + " P=" + P);
        if (P < 0) break;
        if (P > target) { if (forward) zhi = z; else zlo = z; }
        else { if (forward) zlo = z; else zhi = z; }
        if (Math.abs(P - target) < 0.03 * S) break;
      }
      setView(s, v[0], v[1], z);
      // центровка
      double[] c1 = probeBox(s, win, outDir, base);
      if (c1 == null) return;
      double cxp = (c1[0] + c1[2]) / 2.0, cyp = (c1[1] + c1[3]) / 2.0;
      setView(s, v[0] + 0.5, v[1], z);
      double[] cp = probeBox(s, win, outDir, base);
      setView(s, v[0], v[1] + 0.5, z);
      double[] cq = probeBox(s, win, outDir, base);
      double gx = 0, gy = 0;
      if (cp != null) gx = ((cp[0] + cp[2]) / 2.0 - cxp) / 0.5;
      if (cq != null) gy = ((cq[1] + cq[3]) / 2.0 - cyp) / 0.5;
      double panx = v[0], pany = v[1];
      if (Math.abs(gx) > 1e-9) panx = v[0] + (S / 2.0 - cxp) / gx;
      if (Math.abs(gy) > 1e-9) pany = v[1] + (S / 2.0 - cyp) / gy;
      setView(s, panx, pany, z);
      double[] cf = probeBox(s, win, outDir, base);
      if (cf != null) log("exfit final fill=" + (Math.max(cf[2] - cf[0], cf[3] - cf[1]) / (double) S)
        + " center=(" + ((cf[0] + cf[2]) / 2.0) + "," + ((cf[1] + cf[3]) / 2.0) + ")");
    } catch (Throwable e) { log("exfit warn: " + e); }
  }

  static boolean render(Session s, Window win, String path, double W, double H) {
    try {
      // CREO_FMT=bitmap — экспорт как GUI «PNG с настройками» (BitmapImageExportInstructions): A2/A3, 600 dpi, 24-bit.
      boolean bitmap = "bitmap".equalsIgnoreCase(System.getenv("CREO_FMT"));
      if (bitmap && path.toLowerCase().endsWith(".tif")) path = path.substring(0, path.length() - 4) + ".png";
      // Дока CREO13: TIFFImageExportInstructions_Create(double ImageWidth, double ImageHeight) — ПОРЯДОК (W,H), единицы — ДЮЙМЫ.
      RasterImageExportInstructions ins = bitmap
        ? pfcWindow.BitmapImageExportInstructions_Create(W, H)
        : pfcWindow.TIFFImageExportInstructions_Create(W, H);
      try { ins.SetDotsPerInch(DotsPerInch.RASTERDPI_600); } catch (Throwable e) { log("  dpi warn: " + e); }
      try { ins.SetImageDepth(RasterDepth.RASTERDEPTH_24); } catch (Throwable e) { log("  depth warn: " + e); }
      try { ins.SetImageWidth(W); ins.SetImageHeight(H); } catch (Throwable e) { log("  size warn: " + e); }
      // ЭТАП 1: CREO_EXPORT=session — экспорт вида через Session (без UI-слоя окна), иначе через Window.
      boolean viaSession = "session".equalsIgnoreCase(System.getenv("CREO_EXPORT"));
      if (!viaSession && win != null) { win.ExportRasterImage(path, ins); } else { s.ExportCurrentRasterImage(path, ins); }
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
