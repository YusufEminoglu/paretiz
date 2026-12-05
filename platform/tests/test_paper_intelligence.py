"""Makale 01 karar zekâsı ve PlanX Spatial Gini bütünleşme sözleşmeleri."""

from pathlib import Path

import numpy as np

from engine.paper_intelligence import PaperIntelligenceData, mekansal_gini_hesapla


PLATFORM = Path(__file__).resolve().parents[1]
DATA = PaperIntelligenceData(PLATFORM / "data" / "paper01")


def test_catalog_exposes_real_paper_units_and_turkish_interventions() -> None:
    result = DATA.catalog()
    assert result["durum"] == "hazır"
    assert result["mahalle_sayisi"] == 391
    assert result["grid_sayisi"] == 13042
    assert result["nufuslu_grid_sayisi"] > 4000
    assert result["h3_grid_sayisi"] == 8713
    assert result["h3_cozunurluk"] == 9
    assert result["h3_index_sistemi"] == "H3"
    labels = {item["kod"]: item["etiket"] for item in result["mudahale_turleri"]}
    assert labels == {
        "protect": "Koru",
        "upgrade": "İyileştir",
        "connect": "Bağla",
        "create": "Oluştur",
    }


def test_units_return_real_epsg_4326_geojson_with_5253_analysis_contract() -> None:
    result = DATA.units("mahalle", "acil_yetersizlik", limit=3)
    assert result["type"] == "FeatureCollection"
    assert len(result["features"]) == 3
    assert result["properties"]["analitik_crs"] == "EPSG:5253"
    assert result["properties"]["sunum_crs"] == "EPSG:4326"
    first = result["features"][0]
    assert first["properties"]["metrik_etiketi"] == "Acil durum yetersizlik oranı"
    assert first["geometry"]["type"] in {"Polygon", "MultiPolygon"}


def test_grid_map_universe_is_populated_and_uses_robust_colour_breaks() -> None:
    result = DATA.units("grid", "ag_2sfca_800", limit=25000)
    assert result["properties"]["toplam_kayit"] == DATA.catalog()["nufuslu_grid_sayisi"]
    assert result["properties"]["evren"].startswith("Pozitif dasimetrik")
    assert result["properties"]["yuzde5"] <= result["properties"]["medyan"] <= result["properties"]["yuzde95"]
    assert all(feature["properties"]["population_2024_dasymetric"] > 0 for feature in result["features"])


def test_true_h3_cover_retains_null_cells_and_covers_entire_fur() -> None:
    import h3

    result = DATA.units("h3", "ag_2sfca_800", limit=25000)
    props = result["properties"]
    assert props["toplam_kayit"] == props["donen_kayit"] == DATA.catalog()["h3_grid_sayisi"]
    assert props["gecerli_deger_sayisi"] > 0
    assert props["null_hucre_sayisi"] > 0
    assert props["gecerli_deger_sayisi"] + props["null_hucre_sayisi"] == props["donen_kayit"]
    assert props["index_system"] == "H3"
    assert props["h3_resolution"] == 9
    assert props["fur_boundary"]["type"] in {"Polygon", "MultiPolygon"}
    for feature in result["features"]:
        item = feature["properties"]
        assert h3.is_valid_cell(item["h3_index"])
        assert h3.get_resolution(item["h3_index"]) == 9
        assert feature["geometry"]["type"] == "Polygon"
        assert len(feature["geometry"]["coordinates"][0]) == 7

    h3_union = DATA._h3().geometry.union_all()
    fur_union = DATA._mahalle().geometry.union_all()
    assert fur_union.difference(h3_union).area < 1e-6


def test_spatial_gini_closed_form_matches_classic_gini_identity() -> None:
    values = np.asarray([1.0, 2.0, 4.0, 8.0])
    coordinates = np.asarray([[0.0, 0.0], [1.0, 0.0], [2.0, 0.0], [3.0, 0.0]])
    result, contrast = mekansal_gini_hesapla(
        values, coordinates, k_neighbors=1, permutations=19, seed=7
    )
    assert result["gini"] == round(23.0 / 60.0, 8)
    assert abs(result["komsu_bileseni"] + result["komsu_olmayan_bilesen"] - result["gini"]) < 1e-8
    assert result["p_sim"] is not None
    assert len(contrast) == 4


def test_grid_inequality_uses_only_populated_cells() -> None:
    result = DATA.inequality("grid", "ag_2sfca_800", k_neighbors=4, permutations=9, seed=42)
    assert result["analiz"] == "mekansal_esitsizlik_gini"
    assert result["gozlem_sayisi"] <= DATA.catalog()["nufuslu_grid_sayisi"]
    assert result["grid_evreni"].startswith("Yalnız pozitif")
    assert result["kaynak_yontem"].startswith("PlanX GeoStats Lab")


def test_h3_inequality_excludes_only_null_metric_cells() -> None:
    units = DATA.units("h3", "ag_2sfca_800", limit=25000)
    result = DATA.inequality("h3", "ag_2sfca_800", k_neighbors=4, permutations=9, seed=42)
    assert result["analiz"] == "mekansal_esitsizlik_gini"
    assert result["gozlem_sayisi"] == units["properties"]["gecerli_deger_sayisi"]
    assert result["grid_evreni"].startswith("Gerçek H3 r9")


def test_connect_candidates_remain_diagnostic_until_network_recalculation() -> None:
    result = DATA.interventions("connect", limit=2)
    assert result["properties"]["mudahale_turu_tr"] == "Bağla"
    assert "ağ maliyetini yeniden hesaplamadan" in result["properties"]["bilimsel_sinir"]
    assert len(result["features"]) == 2
    assert all(feature["properties"]["ana_optimizasyona_uygun"] is False for feature in result["features"])
