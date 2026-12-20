"""Stock de la empresa Autopartes (Abastecimiento, 19-12-2026).

Parte del stock de Curifor paso a Autopartes sin moverse de bodega. El motor lo
suma al de Curifor, solo en las bodegas que ya conocia: "DOC PENDIENTE" no es
stock vigente.
"""
import polars as pl
from conftest import escribir_xlsx

from src.jobs import correr_motor_real as job
from src.motor import fuentes_reales as F

CAB = ["Producto", "Bodega", "Stock", "Costo"]


def _cargar(tmp_path, curifor, autopartes):
    cur = escribir_xlsx(tmp_path / "STOCK_BODEGAS_CURIFOR.xlsx", CAB, curifor)
    fro = escribir_xlsx(tmp_path / "stock_frontera.xlsx", CAB, [["17 F", "LINDEROS", 1, "1"]])
    aut = (escribir_xlsx(tmp_path / "stock_autopartes.xlsx", CAB, autopartes)
           if autopartes is not None else None)
    # Seguimiento y ventas del snapshot: aca solo importa el stock.
    s = {"seguimiento.csv": "Producto,SucursalID", "seguimiento_transito.csv": "Producto,SucursalID",
         "seguimiento_lt.csv": "Producto,SucursalID", "ventas_12m.csv": "Producto,SucursalID"}
    for n, cab in s.items():
        (tmp_path / n).write_text(cab + "\n", encoding="utf-8")
    return F.cargar_fuentes_reales(stock_curifor_xlsx=cur, stock_frontera_xlsx=fro,
                                   snapshot_dir=tmp_path, stock_autopartes_xlsx=aut)


def test_doc_pendiente_y_las_bodegas_desconocidas_no_cuentan(tmp_path, capsys):
    p = escribir_xlsx(tmp_path / "a.xlsx", CAB, [
        ["17 a", "CD REPUESTOS", 5, "100,0"], ["17 B", "DOC PENDIENTE", 3884, "100,0"],
        ["17 C", "BODEGA INVENTADA", 7, "100,0"], ["17 D", "CHILLAN2", 2, "100,0"]])
    df = F.leer_stock_autopartes(p)

    assert df.select(["Producto", "SucursalID", "Stock"]).rows() == [
        ("17 A", "CD REPUESTOS", 5), ("17 D", "CHILLAN VIEJO", 2)]
    salida = capsys.readouterr().out
    assert "DOC PENDIENTE" in salida and "BODEGA INVENTADA" in salida


def test_se_suma_al_stock_de_curifor_en_la_misma_bodega(tmp_path):
    f = _cargar(tmp_path, [["17 A", "TALCA", 10, "100"]],
                [["17 A", "TALCA", 4, "100"], ["17 A", "DOC PENDIENTE", 99, "100"]])
    total = f["stock"].group_by(["Producto", "SucursalID"]).agg(pl.col("Stock").sum())
    assert total.rows() == [("17 A", "TALCA", 14)]


def test_el_costo_de_curifor_manda_y_autopartes_llena_lo_que_falta(tmp_path):
    f = _cargar(tmp_path, [["17 A", "TALCA", 10, "100"]],
                [["17 A", "TALCA", 4, "999"], ["17 B", "TALCA", 1, "50"]])
    assert sorted(f["costo"].rows()) == [("17 A", "100"), ("17 B", "50")]


def test_sin_el_archivo_queda_solo_curifor(tmp_path):
    f = _cargar(tmp_path, [["17 A", "TALCA", 10, "100"]], None)
    assert f["stock"].rows() == [("17 A", "TALCA", 10)]
    assert f["stock_bodegas_autopartes"].is_empty()


def test_se_publica_con_su_propia_empresa(tmp_path, monkeypatch):
    monkeypatch.setattr(job, "SALIDA_STOCK", tmp_path / "s.csv")
    f = _cargar(tmp_path, [["17 A", "TALCA", 10, "100"]], [["17 A", "TALCA", 4, "100"]])
    job._guardar_stock_unificado(f)
    s = pl.read_csv(tmp_path / "s.csv").filter(pl.col("producto") == "17 A")
    assert sorted(s.select(["origen", "stock"]).rows()) == [("AUTOPARTES", 4.0), ("CURIFOR", 10.0)]


def test_un_nombre_con_bodegas_no_se_confunde_con_el_stock_de_curifor():
    from src.motor import fuentes

    nombre = "Stock bodegas Autopartes.xlsx"
    assert [c for c, s in fuentes.FUENTES.items() if fuentes._matchea(nombre, s)] == ["stock_autopartes"]
