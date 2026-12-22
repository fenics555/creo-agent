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
    double W = a.length > 3 ? Double.parseDouble(a[3]) : 940.0 / 600.0;
    double H = a.length > 4 ? Double.parseDouble(a[4]) : 940.0 / 600.0;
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
      try { m.Display(); log("display ok"); } catch (Throwable de) { log("DISPLAY FAIL: " + de); }
      try { s.FlushCurrentWindow(); } catch (Throwable fe) { log("flush warn: " + fe); }
      Window win = s.GetCurrentWindow();
      log("window=" + (win == null ? "null" : (win.GetId() + " " + win.GetWidth() + "x" + win.GetHeight())));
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

      boolean isAsm = m instanceof com.ptc.pfc.pfcAssembly.Assembly;
      if (!isAsm) {
        fails += render(s, out + base + "-jpeg1.tif", W, H) ? 0 : 1;
      } else {
        Assembly asm = (Assembly) m;
        if (mode.equals("base") || mode.equals("both")) {
          try { asm.UnExplode(); log("unexplode ok"); } catch (Throwable ue) { log("unexplode warn: " + ue); }
          fails += render(s, out + base + "-jpeg1.tif", W, H) ? 0 : 1;
        }
        if (mode.equals("exploded") || mode.equals("both")) {
          try { asm.Explode(); log("explode ok"); } catch (Throwable ee) { log("explode warn: " + ee); }
          fails += render(s, out + base + "-jpeg2.tif", W, H) ? 0 : 1;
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

  static boolean render(Session s, String path, double W, double H) {
    try {
      // Дока CREO13: TIFFImageExportInstructions_Create(double ImageWidth, double ImageHeight) — ПОРЯДОК (W,H), единицы — ДЮЙМЫ.
      RasterImageExportInstructions ins = pfcWindow.TIFFImageExportInstructions_Create(W, H);
      try { ins.SetDotsPerInch(DotsPerInch.RASTERDPI_600); } catch (Throwable e) { log("  dpi warn: " + e); }
      try { ins.SetImageDepth(RasterDepth.RASTERDEPTH_24); } catch (Throwable e) { log("  depth warn: " + e); }
      try { ins.SetImageWidth(W); ins.SetImageHeight(H); } catch (Throwable e) { log("  size warn: " + e); }
      s.ExportCurrentRasterImage(path, ins);
      File f = new File(path);
      log("  OK " + f.getName() + " " + f.length() + " bytes");
      return f.length() > 0;
    } catch (Throwable e) {
      log("  RASTER FAIL " + path + ": " + e);
      return false;
    }
  }
}
