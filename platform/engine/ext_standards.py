"""Yeşil Alan Standartları / Green-Space Standards engine.

Read-only, exploratory comparison of existing public park supply (and,
optionally, a selected published portfolio) across Izmir FUR's 391 mahalles
and 11 districts against commonly referenced green-space provision standards:

1. Per-capita public green/park area (EPSG:5253 polygon area of daily parks):
   - ``mpyy_10``: 10 m²/person (Mekânsal Planlar Yapım Yönetmeliği, 2014, Ek-2;
     explicitly documented as a planning standard measured here against
     existing park area — "planlama standardı, mevcut alan ölçüsüdür").
   - ``who_9``: 9 m²/person ("sıkça atıf yapılan WHO değeri" — not claimed as
     an official WHO standard).
2. Proximity (share of demand-node population ``tf_demand_nodes.d_n``):
   - ``walk_5m``: network walking time <= 300 s (5 min, ≈ 375 m at 4.5 km/h).
   - ``walk_10m``: network walking time <= 600 s (10 min, ≈ 750 m at 4.5 km/h).
   - ``euclid_300m``: Euclidean 300 m straight-line distance in EPSG:5253 to
     the nearest park edge (the "300" part of 3-30-300; labelled Öklid).
   - ``rule_3_trees`` & ``rule_30_canopy``: the "3" and "30" parts of 3-30-300
     require tree-visibility / tree-canopy data and are reported as "Veri yok"
     (``None``) with an explicit explanation — never 0.
3. Minimum park size tiers (count of parks and population per ha in each tier):
   - ``<0.5 ha``, ``0.5–2 ha``, ``2–10 ha``, ``>10 ha``.

Portfolio rules:
- ``create`` candidates add park area (EPSG:5253 ``geometry.area``, identical
  to ``area_m2`` in ``tf_candidates``), park tier counts, and proximity access.
- ``upgrade`` candidates add capacity only, NOT park area or park count. In
  proximity they are evaluated via ``min(baseline, candidate_cost)``, so they
  only affect proximity when an upgrade site was not already in the baseline
  daily supply (rare; most upgrades are already existing daily parks).

Missing values stay ``None`` ("Veri yok"), never zero-filled.

Emergency (afet) mode (``mode="emergency"``):
- Supply = usable assembly area of capacity scenario S2 (short-term sheltering),
  read directly from ``usable_m2_S2`` of ``tf_facilities_existing`` (existing open
  spaces) and ``tf_candidates`` (create AND upgrade candidates). The model's
  capacity ``K_S2`` / ``dK_S2`` (persons) equals usable m² / 3.5 m² per person
  (paper01 ``config.CAPACITY_SCENARIOS``; verified ratio). 427 existing spaces have
  ``K_S2 = 0``: they count as sites without usable capacity (0 m²), not missing.
- Rules: usable assembly m² per person vs 1.5 m²/kişi (AFAD toplanma alanı planning
  reference) with 1.0 and 2.5 m²/kişi variants; emergency walking access within
  5 / 10 min on the degraded N1 network, where node time = OD ``cost_s_N1`` +
  ``tf_demand_nodes.connector_s_mean`` (the allocation cost convention; checked
  against S0091's allocation file within 0.05 s).
"""

from __future__ import annotations

from engine.placenames import district_name as _ilce_ad, mahalle_name as _mahalle_ad

import copy
import csv
import io
import json
import math
import threading
from pathlib import Path
from typing import Any

import numpy as np

from engine.ext_sites import MODES, SitesUnavailable

# --------------------------------------------------------------------------- rule & tier definitions
SIZE_TIERS: tuple[dict[str, Any], ...] = (
    {"key": "lt_0_5", "min_m2": 0.0, "max_m2": 5_000.0, "label_tr": "<0,5 ha", "label_en": "<0.5 ha"},
    {"key": "0_5_to_2", "min_m2": 5_000.0, "max_m2": 20_000.0, "label_tr": "0,5–2 ha", "label_en": "0.5–2 ha"},
    {"key": "2_to_10", "min_m2": 20_000.0, "max_m2": 100_000.0, "label_tr": "2–10 ha", "label_en": "2–10 ha"},
    {"key": "gt_10", "min_m2": 100_000.0, "max_m2": math.inf, "label_tr": ">10 ha", "label_en": ">10 ha"},
)

DEFAULT_RULES: tuple[dict[str, Any], ...] = (
    {
        "id": "mpyy_10",
        "category": "area_per_capita",
        "enabled": True,
        "editable": True,
        "data_available": True,
        "threshold": 10.0,
        "min": 0.5,
        "max": 200.0,
        "step": 0.5,
        "target_share": None,
        "unit": "m2_per_person",
        "unit_tr": "m²/kişi",
        "unit_en": "m²/person",
        "title_tr": "MPYY kişi başı park ve yeşil alan (10 m²/kişi)",
        "title_en": "Spatial Plan regulation green area (10 m²/person)",
        "source_tr": (
            "Mekânsal Planlar Yapım Yönetmeliği (2014, Ek-2 tablo): park, çocuk bahçesi ve oyun alanı "
            "için kişi başı 10 m² — planlama standardı, mevcut alan ölçüsüdür."
        ),
        "source_en": (
            "Spatial Plans Construction Regulation (Mekânsal Planlar Yapım Yönetmeliği, 2014, Annex-2): "
            "10 m²/person for parks and play areas — a planning standard measured here against existing park area."
        ),
        "note_tr": "Planlama standardı, mevcut alan ölçüsüdür (imar planı hakkı değil, mevcut günlük park envanteri).",
        "note_en": "Planning standard measured against existing daily park inventory.",
    },
    {
        "id": "who_9",
        "category": "area_per_capita",
        "enabled": True,
        "editable": True,
        "data_available": True,
        "threshold": 9.0,
        "min": 0.5,
        "max": 200.0,
        "step": 0.5,
        "target_share": None,
        "unit": "m2_per_person",
        "unit_tr": "m²/kişi",
        "unit_en": "m²/person",
        "title_tr": "Sıkça atıf yapılan WHO değeri (9 m²/kişi)",
        "title_en": "Often-cited WHO figure (9 m²/person)",
        "source_tr": (
            "Sıkça atıf yapılan WHO değeri (9 m²/kişi); resmî bir DSÖ/WHO standardı değildir, "
            "literatürde yaygın karşılaştırma eşiği olarak anılır."
        ),
        "source_en": (
            "Often-cited WHO figure (9 m²/person); not an official WHO standard, included as a "
            "widely referenced literature benchmark."
        ),
        "note_tr": "Resmî bir WHO standardı değildir; sıkça atıf yapılan karşılaştırma değeridir.",
        "note_en": "Not claimed to be an official WHO standard; widely cited benchmark only.",
    },
    {
        "id": "walk_5m",
        "category": "proximity_network",
        "enabled": True,
        "editable": True,
        "data_available": True,
        "threshold": 300.0,
        "min": 30.0,
        "max": 1800.0,
        "step": 30.0,
        "target_share": 0.80,
        "unit": "seconds",
        "unit_tr": "saniye (yürüyüş)",
        "unit_en": "seconds (walk)",
        "title_tr": "5 dk yaya ağı yakınlığı (300 s ≈ 375 m)",
        "title_en": "5-minute network walk proximity (300 s ≈ 375 m)",
        "source_tr": (
            "Yaya ağı OD matrisi (tf_od_node_facility, 4,5 km/sa): en yakın parka yürüme süresi ≤ 300 s "
            "(≈ 375 m) olan talep düğümü nüfus payı."
        ),
        "source_en": (
            "Walking network OD baseline (tf_od_node_facility, 4.5 km/h): share of demand-node residents "
            "within 300 s (≈ 375 m) walking time of the nearest park."
        ),
        "note_tr": "Uyum bayrağı, hedef nüfus kapsama oranına (varsayılan %80) göre değerlendirilir.",
        "note_en": "Compliance compares population share within threshold against the target coverage (default 80%).",
    },
    {
        "id": "walk_10m",
        "category": "proximity_network",
        "enabled": True,
        "editable": True,
        "data_available": True,
        "threshold": 600.0,
        "min": 30.0,
        "max": 1800.0,
        "step": 30.0,
        "target_share": 0.80,
        "unit": "seconds",
        "unit_tr": "saniye (yürüyüş)",
        "unit_en": "seconds (walk)",
        "title_tr": "10 dk yaya ağı yakınlığı (600 s ≈ 750 m)",
        "title_en": "10-minute network walk proximity (600 s ≈ 750 m)",
        "source_tr": (
            "Yaya ağı OD matrisi (tf_od_node_facility, 4,5 km/sa): en yakın parka yürüme süresi ≤ 600 s "
            "(≈ 750 m) olan talep düğümü nüfus payı."
        ),
        "source_en": (
            "Walking network OD baseline (tf_od_node_facility, 4.5 km/h): share of demand-node residents "
            "within 600 s (≈ 750 m) walking time of the nearest park."
        ),
        "note_tr": "Uyum bayrağı, hedef nüfus kapsama oranına (varsayılan %80) göre değerlendirilir.",
        "note_en": "Compliance compares population share within threshold against the target coverage (default 80%).",
    },
    {
        "id": "euclid_300m",
        "category": "proximity_euclidean",
        "enabled": True,
        "editable": True,
        "data_available": True,
        "threshold": 300.0,
        "min": 50.0,
        "max": 2000.0,
        "step": 25.0,
        "target_share": 0.80,
        "unit": "metres",
        "unit_tr": "m (Öklid)",
        "unit_en": "m (Euclidean)",
        "title_tr": "Öklid 300 m park yakınlığı (3-30-300: '300')",
        "title_en": "Euclidean 300 m proximity (3-30-300: '300' part)",
        "source_tr": (
            "3-30-300 çerçevesinin Öklid 300 m bileşeni (Konijnendijk): EPSG:5253 düzleminde talep "
            "düğümünden en yakın park kenarına kuş uçuşu mesafe ≤ 300 m. Ağ yürüme süresi değildir."
        ),
        "source_en": (
            "The '300' Euclidean proximity part of the 3-30-300 framework (Konijnendijk): straight-line "
            "distance in EPSG:5253 from demand node to nearest park edge <= 300 m (not network walking time)."
        ),
        "note_tr": "Yalnız Öklid 300 m ölçüsüdür; ağ eğimi ve yol dolambaçlılığını içermez.",
        "note_en": "Euclidean straight-line measure only; excludes street network detours and slope.",
    },
    {
        "id": "rule_3_trees",
        "category": "tree_visibility",
        "enabled": True,
        "editable": False,
        "data_available": False,
        "threshold": 3.0,
        "min": None,
        "max": None,
        "step": None,
        "target_share": None,
        "unit": "trees",
        "unit_tr": "ağaç",
        "unit_en": "trees",
        "title_tr": "3-30-300: Her konuttan 3 ağaç görünürlüğü",
        "title_en": "3-30-300: 3 trees visible from every home",
        "source_tr": (
            "3-30-300 kuralının '3' bileşeni (Konijnendijk): bireysel ağaç konumu / görünürlük "
            "envanteri gerektirir."
        ),
        "source_en": (
            "The '3' component of the 3-30-300 rule (Konijnendijk): requires street/parcel tree-point "
            "visibility data."
        ),
        "note_tr": "Veri yok: tez park envanterinde bina-düzeyi ağaç görünürlüğü verisi bulunmamaktadır (asla 0 sayılmaz).",
        "note_en": "No data: building-level tree visibility data are not available in the park inventory (never zero-filled).",
    },
    {
        "id": "rule_30_canopy",
        "category": "tree_canopy",
        "enabled": True,
        "editable": False,
        "data_available": False,
        "threshold": 30.0,
        "min": None,
        "max": None,
        "step": None,
        "target_share": None,
        "unit": "percent",
        "unit_tr": "% taç örtüsü",
        "unit_en": "% canopy",
        "title_tr": "3-30-300: Mahallede %30 ağaç taç örtüsü",
        "title_en": "3-30-300: 30% neighbourhood tree canopy cover",
        "source_tr": (
            "3-30-300 kuralının '30' bileşeni (Konijnendijk): mahalle geneli ağaç taç örtüsü "
            "(LiDAR / yüksek çözünürlüklü bitki örtüsü) verisi gerektirir."
        ),
        "source_en": (
            "The '30' component of the 3-30-300 rule (Konijnendijk): requires neighbourhood tree-canopy "
            "cover (LiDAR / vegetation) data."
        ),
        "note_tr": "Veri yok: mahalle ağaç taç örtüsü verisi bu veri setinde yoktur (asla 0 sayılmaz).",
        "note_en": "No data: neighbourhood tree-canopy cover data are not in this dataset (never zero-filled).",
    },
    {
        "id": "size_tiers",
        "category": "size_tiers",
        "enabled": True,
        "editable": False,
        "data_available": True,
        "threshold": None,
        "min": None,
        "max": None,
        "step": None,
        "target_share": None,
        "unit": "hectares",
        "unit_tr": "ha kademeleri",
        "unit_en": "ha tiers",
        "title_tr": "Park büyüklük kademeleri (<0,5 · 0,5–2 · 2–10 · >10 ha)",
        "title_en": "Minimum park size tiers (<0.5 · 0.5–2 · 2–10 · >10 ha)",
        "source_tr": (
            "Büyüklük kademelerine göre park sayısı ve kademe başına hektar başına düşen nüfus "
            "(kişi/ha); EPSG:5253 poligon alanı."
        ),
        "source_en": (
            "Park count and population per hectare of park (persons/ha) across four area tiers "
            "in EPSG:5253."
        ),
        "note_tr": "Betimleyici kademe dağılımıdır; iyileştirme (upgrade) adayları yeni alan veya yeni park sayısı eklemez.",
        "note_en": "Descriptive tier breakdown; upgrade candidates add capacity, not area or park count.",
    },
)

RULE_INDEX: dict[str, dict[str, Any]] = {r["id"]: r for r in DEFAULT_RULES}

# --------------------------------------------------------------------------- emergency (afet) mode
EMERGENCY_SCENARIO: dict[str, Any] = {
    "S": "S2",
    "scenario": "S2_short_term_shelter",
    "existing_col": "usable_m2_S2",
    "capacity_col": "K_S2",
    "candidate_col": "usable_m2_S2",
    "candidate_capacity_col": "dK_S2",
    "m2_per_person_model": 3.5,
    "network": "N1",
    "cost_col": "cost_s_N1",
    "usable_area_source_tr": (
        "Kullanılabilir toplanma alanı doğrudan usable_m2_S2 sütunundan okunur (tf_facilities_existing ve "
        "tf_candidates); modelin kapasitesi K_S2 / dK_S2 = usable_m2_S2 / 3,5 m² kişi başı (S2 kısa süreli barınma)."
    ),
    "usable_area_source_en": (
        "Usable assembly area is read directly from the usable_m2_S2 column (tf_facilities_existing and "
        "tf_candidates); the model capacity K_S2 / dK_S2 = usable_m2_S2 / 3.5 m² per person (S2 short-term shelter)."
    ),
}

EMERGENCY_RULES: tuple[dict[str, Any], ...] = (
    {
        "id": "afad_1_5",
        "category": "assembly_per_capita",
        "enabled": True,
        "editable": True,
        "data_available": True,
        "in_combined": True,
        "variant_of": None,
        "threshold": 1.5,
        "min": 0.25,
        "max": 20.0,
        "step": 0.25,
        "target_share": None,
        "unit": "m2_per_person",
        "unit_tr": "m²/kişi",
        "unit_en": "m²/person",
        "title_tr": "Kişi başı kullanılabilir toplanma alanı (1,5 m²/kişi)",
        "title_en": "Usable assembly area per person (1.5 m²/person)",
        "source_tr": (
            "AFAD toplanma alanı planlama referansı: kişi başı 1,5 m² kullanılabilir toplanma alanı. "
            "Planlama referansıdır, yasal uyum denetimi değildir. Alan, S2 senaryosunun kenar çekilmesi, "
            "enkaz gölgesi ve eğim düşülmüş kullanılabilir alanıdır (usable_m2_S2)."
        ),
        "source_en": (
            "AFAD assembly-area planning reference: 1.5 m² of usable assembly area per person. A planning "
            "reference, not a legal compliance check. Area is the S2 usable area after edge setback, debris "
            "shadow and slope deductions (usable_m2_S2)."
        ),
        "note_tr": "Kapasitesi 0 olan açık alanlar (K_S2 = 0) kapasitesiz site olarak 0 m² sayılır; eksik veri değildir.",
        "note_en": "Open spaces with K_S2 = 0 count as sites without usable capacity (0 m²), not as missing data.",
    },
    {
        "id": "afad_1_0",
        "category": "assembly_per_capita",
        "enabled": True,
        "editable": True,
        "data_available": True,
        "in_combined": False,
        "variant_of": "afad_1_5",
        "threshold": 1.0,
        "min": 0.25,
        "max": 20.0,
        "step": 0.25,
        "target_share": None,
        "unit": "m2_per_person",
        "unit_tr": "m²/kişi",
        "unit_en": "m²/person",
        "title_tr": "Alt değişken: 1,0 m²/kişi toplanma alanı",
        "title_en": "Lower variant: 1.0 m²/person assembly area",
        "source_tr": (
            "Platformun DİRİ kaynaklı toplanma alanı kurallarında kullanılan alt değer (1,0 m²/kişi); "
            "duyarlılık değişkeni olarak gösterilir, planlama referansıdır."
        ),
        "source_en": (
            "Lower value used by the platform's DİRİ-derived assembly-area rules (1.0 m²/person); shown as a "
            "sensitivity variant, a planning reference."
        ),
        "note_tr": "Değişken kural: birleşik uyum sayımına katılmaz.",
        "note_en": "Variant rule: not part of the combined compliance count.",
    },
    {
        "id": "afad_2_5",
        "category": "assembly_per_capita",
        "enabled": True,
        "editable": True,
        "data_available": True,
        "in_combined": False,
        "variant_of": "afad_1_5",
        "threshold": 2.5,
        "min": 0.25,
        "max": 20.0,
        "step": 0.25,
        "target_share": None,
        "unit": "m2_per_person",
        "unit_tr": "m²/kişi",
        "unit_en": "m²/person",
        "title_tr": "Üst değişken: 2,5 m²/kişi toplanma alanı",
        "title_en": "Upper variant: 2.5 m²/person assembly area",
        "source_tr": (
            "Platformun DİRİ kaynaklı toplanma alanı kurallarında kullanılan üst değer (2,5 m²/kişi; kaynak yeşil "
            "alan katmanındaki kapasite çarpanıyla aynı); duyarlılık değişkeni, planlama referansıdır."
        ),
        "source_en": (
            "Upper value used by the platform's DİRİ-derived assembly-area rules (2.5 m²/person, the same as the "
            "capacity multiplier shipped with the source green-space layer); a sensitivity variant, a planning reference."
        ),
        "note_tr": "Değişken kural: birleşik uyum sayımına katılmaz.",
        "note_en": "Variant rule: not part of the combined compliance count.",
    },
    {
        "id": "ewalk_5m",
        "category": "proximity_network_emergency",
        "enabled": True,
        "editable": True,
        "data_available": True,
        "in_combined": True,
        "variant_of": None,
        "threshold": 300.0,
        "min": 30.0,
        "max": 1800.0,
        "step": 30.0,
        "target_share": 0.80,
        "unit": "seconds",
        "unit_tr": "saniye (N1 yürüyüş)",
        "unit_en": "seconds (N1 walk)",
        "title_tr": "Afet yürüyüş erişimi 5 dk (N1 bozulmuş ağ)",
        "title_en": "Emergency walking access 5 min (N1 degraded network)",
        "source_tr": (
            "N1 bozulmuş yaya ağı (eğim + enkaz yavaşlaması): düğüm süresi = OD cost_s_N1 + bağlantı süresi "
            "(tf_demand_nodes.connector_s_mean); en yakın afet açık alanına ≤ 300 s olan talep nüfusu payı."
        ),
        "source_en": (
            "N1 degraded walking network (slope + debris slowdown): node time = OD cost_s_N1 + connector time "
            "(tf_demand_nodes.connector_s_mean); share of demand population within 300 s of the nearest emergency open space."
        ),
        "note_tr": "Taban arz tf_facilities_existing'in tamamıdır (kapasitesi 0 olanlar dahil); yalnız kapasiteli siteler FUR toplamında ayrıca verilir.",
        "note_en": "Baseline supply is all of tf_facilities_existing (zero-capacity sites included); a capacity-only variant is reported in FUR totals.",
    },
    {
        "id": "ewalk_10m",
        "category": "proximity_network_emergency",
        "enabled": True,
        "editable": True,
        "data_available": True,
        "in_combined": True,
        "variant_of": None,
        "threshold": 600.0,
        "min": 30.0,
        "max": 1800.0,
        "step": 30.0,
        "target_share": 0.80,
        "unit": "seconds",
        "unit_tr": "saniye (N1 yürüyüş)",
        "unit_en": "seconds (N1 walk)",
        "title_tr": "Afet yürüyüş erişimi 10 dk (N1 bozulmuş ağ)",
        "title_en": "Emergency walking access 10 min (N1 degraded network)",
        "source_tr": (
            "N1 bozulmuş yaya ağı: düğüm süresi = OD cost_s_N1 + connector_s_mean; en yakın afet açık alanına "
            "≤ 600 s olan talep nüfusu payı."
        ),
        "source_en": (
            "N1 degraded walking network: node time = OD cost_s_N1 + connector_s_mean; share of demand population "
            "within 600 s of the nearest emergency open space."
        ),
        "note_tr": "Uyum bayrağı, hedef nüfus kapsama oranına (varsayılan %80) göre değerlendirilir.",
        "note_en": "Compliance compares population share within threshold against the target coverage (default 80%).",
    },
)

EMERGENCY_AREA_RULES = ("afad_1_5", "afad_1_0", "afad_2_5")
EMERGENCY_PROX_RULES = ("ewalk_5m", "ewalk_10m")
EMERGENCY_RULE_IDS = EMERGENCY_AREA_RULES + EMERGENCY_PROX_RULES
STANDARDS_MODES = ("daily", "emergency")

AREA_DEFINITION_TR = (
    "Park alanı = EPSG:5253 (TUREF / TM27) projeksiyonunda poligon geometri alanı "
    "(tf_facilities_existing_daily.net_area_m2 ve tf_candidates.area_m2 ile birebir örtüşür). "
    "Yalnız günlük park arzına dahil mevcut parklar (in_daily_supply = True) taban alana katılır."
)
UPGRADE_RULE_TR = (
    "İyileştirme (upgrade) adayları yeni park alanı değil kapasite ekler: alan ve park sayısı toplamına katılmaz; "
    "yakınlıkta ise yalnızca erişim süresini/mesafesini gerçekten düşürenler (mevcut günlük arzda olmayan nadir "
    "durumlar) min(taban, aday) kuralıyla etki eder. Yeni park (create) adayları hem alan hem erişim ekler."
)


class StandardsNotFound(LookupError):
    """Unknown run or solution (HTTP 404)."""


class StandardsUnavailable(RuntimeError):
    """Required data table is missing or unreadable (HTTP 503)."""


def _f(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _ratio(num: float, den: float) -> float | None:
    return float(num / den) if den > 0 else None


def _fmt_thr(value: float, lang: str) -> str:
    """1.5 -> '1,5' (tr) / '1.5' (en); 10.0 -> '10'."""
    txt = f"{float(value):.2f}".rstrip("0").rstrip(".")
    return txt.replace(".", ",") if lang == "tr" else txt


def _retitle(rule: dict[str, Any], default: float) -> None:
    """Rebuild threshold-bearing titles from the actual threshold.

    An edited threshold must never keep the default's label (e.g. an afad_1_5 rule
    edited to 2 m²/kişi must not read "1,5 m²/kişi"). The source text (the external
    reference value) is kept; a note records the edit.
    """
    new = float(rule["threshold"])
    unit = rule.get("unit")
    pairs: list[tuple[str, str]] = []
    if unit == "m2_per_person":
        for lang, u in (("tr", " m²/kişi"), ("en", " m²/person")):
            olds = {_fmt_thr(default, lang), f"{default:.1f}".replace(".", "," if lang == "tr" else ".")}
            pairs += [(o + u, _fmt_thr(new, lang) + u) for o in olds]
    elif unit == "seconds":
        mins_old, mins_new = default / 60.0, new / 60.0
        pairs += [
            (f"{_fmt_thr(mins_old, 'tr')} dk", f"{_fmt_thr(mins_new, 'tr')} dk"),
            (f"{_fmt_thr(mins_old, 'en')}-minute", f"{_fmt_thr(mins_new, 'en')}-minute"),
            (f"{_fmt_thr(mins_old, 'en')} min", f"{_fmt_thr(mins_new, 'en')} min"),
            (f"({_fmt_thr(default, 'en')} s ≈ {round(default * 1.25)} m)", f"({_fmt_thr(new, 'en')} s ≈ {round(new * 1.25)} m)"),
        ]
    elif unit == "metres":
        pairs += [(f" {_fmt_thr(default, 'en')} m ", f" {_fmt_thr(new, 'en')} m ")]
    for key in ("title_tr", "title_en"):
        text = rule.get(key)
        if not isinstance(text, str):
            continue
        for old, repl in pairs:
            text = text.replace(old, repl)
        rule[key] = text
    rule["threshold_default"] = float(default)
    rule["threshold_edited"] = True
    rule["note_tr"] = (str(rule.get("note_tr") or "") + f" Eşik kullanıcı tarafından {_fmt_thr(new, 'tr')} olarak "
                       f"değiştirildi (kaynak referansı: {_fmt_thr(default, 'tr')}).").strip()
    rule["note_en"] = (str(rule.get("note_en") or "") + f" Threshold edited by the user to {_fmt_thr(new, 'en')} "
                       f"(source reference: {_fmt_thr(default, 'en')}).").strip()


def _deficit_sum(rows: list[dict[str, Any]], key: str) -> tuple[float | None, int]:
    """Sum of a deficit column over populated rows; None ("Veri yok") if any populated row is unknown."""
    vals = [r[key] for r in rows if r["pop"]]
    missing = sum(1 for v in vals if v is None)
    return (None if missing else float(sum(vals))), missing


def _deficit_sums(rows: list[dict[str, Any]], rule_ids: tuple[str, ...]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for rid in rule_ids:
        miss = 0
        for suf in ("before", "after"):
            val, m = _deficit_sum(rows, f"deficit_m2_{rid}_{suf}")
            out[f"mahalle_deficit_sum_{rid}_{suf}"] = val
            miss = max(miss, m)
        out[f"mahalle_deficit_sum_{rid}_n_missing"] = miss
    return out


def _compliance_counts(
    rows: list[dict[str, Any]], rule_ids: tuple[str, ...], rules_by_id: dict[str, dict[str, Any]], n_combined: int,
) -> dict[str, dict[str, Any]]:
    """Mahalle counts per rule; a disabled rule is not counted and "all" reports no_rules when nothing is active."""
    def counts(cid: str) -> dict[str, Any]:
        kb, ka = f"compliant_{cid}_before", f"compliant_{cid}_after"
        return {
            "meets_before": sum(1 for r in rows if r[kb] is True),
            "fails_before": sum(1 for r in rows if r[kb] is False),
            "meets_after": sum(1 for r in rows if r[ka] is True),
            "fails_after": sum(1 for r in rows if r[ka] is False),
            "no_data": sum(1 for r in rows if r[kb] is None),
        }

    empty = {"meets_before": None, "fails_before": None, "meets_after": None, "fails_after": None, "no_data": None}
    out: dict[str, dict[str, Any]] = {}
    for cid in rule_ids:
        if not rules_by_id[cid].get("enabled", True):
            out[cid] = {**empty, "enabled": False, "status": "disabled"}
        else:
            out[cid] = {**counts(cid), "enabled": True, "status": "ok"}
    if n_combined <= 0:
        out["all"] = {**empty, "n_rules": 0, "status": "no_rules"}
    else:
        out["all"] = {**counts("all"), "n_rules": int(n_combined), "status": "ok"}
    return out


def _check_mode(mode: str) -> str:
    if mode not in STANDARDS_MODES:
        raise ValueError("mode 'daily' veya 'emergency' olmalıdır.")
    return mode


def default_rules(mode: str = "daily") -> list[dict[str, Any]]:
    _check_mode(mode)
    src = EMERGENCY_RULES if mode == "emergency" else DEFAULT_RULES
    return [copy.deepcopy(r) for r in src]


def parse_rules(
    raw: str | dict[str, Any] | list[dict[str, Any]] | None,
    mode: str = "daily",
) -> list[dict[str, Any]]:
    """Parse and validate user-supplied rule overrides, returning a full rule list.

    Accepts:
    - ``None`` / empty string -> defaults
    - JSON string (decoded to dict or list)
    - dict mapping ``rule_id -> threshold`` or ``rule_id -> {"threshold": ..., "enabled": ..., "target_share": ...}``
    - list of dicts ``[{"id": "...", "threshold": ..., "enabled": ..., "target_share": ...}, ...]``
    Raises ``ValueError`` (mapped to HTTP 422) on invalid syntax or bad thresholds.
    """
    rules = default_rules(mode)
    by_id = {r["id"]: r for r in rules}
    if raw is None or raw == "":
        return rules
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except ValueError as exc:
            raise ValueError(f"rules parametresi geçerli JSON olmalıdır: {exc}") from exc
    else:
        parsed = raw

    updates: list[tuple[str, Any]] = []
    if isinstance(parsed, dict):
        for k, v in parsed.items():
            updates.append((str(k), v))
    elif isinstance(parsed, list):
        for item in parsed:
            if not isinstance(item, dict) or "id" not in item:
                raise ValueError("rules listesindeki her öğe 'id' alanı içeren bir nesne olmalıdır.")
            updates.append((str(item["id"]), item))
    else:
        raise ValueError("rules bir JSON nesnesi veya listesi olmalıdır.")

    for rid, patch in updates:
        if rid not in by_id:
            raise ValueError(f"Bilinmeyen standart kuralı: {rid}")
        rule = by_id[rid]
        if isinstance(patch, (int, float)) and not isinstance(patch, bool):
            patch = {"threshold": patch}
        elif not isinstance(patch, dict):
            raise ValueError(f"{rid} için kural ayarı sayı veya nesne olmalıdır.")

        if "enabled" in patch:
            if not isinstance(patch["enabled"], bool):
                raise ValueError(f"{rid}.enabled mantıksal (bool) olmalıdır.")
            rule["enabled"] = patch["enabled"]

        if "threshold" in patch and patch["threshold"] is not None:
            if not rule["editable"]:
                raise ValueError(f"{rid} kuralının eşiği düzenlenemez.")
            val = patch["threshold"]
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                raise ValueError(f"{rid}.threshold sayısal olmalıdır.")
            num = float(val)
            if not math.isfinite(num):
                raise ValueError(f"{rid}.threshold sonlu bir sayı olmalıdır.")
            lo = rule["min"] if rule["min"] is not None else 0.0
            hi = rule["max"] if rule["max"] is not None else math.inf
            if num <= 0 or num < lo or num > hi:
                raise ValueError(f"{rid}.threshold [{lo}, {hi}] aralığında ve > 0 olmalıdır (verilen: {num}).")
            rule["threshold"] = num

        if "target_share" in patch and patch["target_share"] is not None:
            if rule["target_share"] is None:
                raise ValueError(f"{rid} kuralı target_share kullanmaz.")
            ts = patch["target_share"]
            if isinstance(ts, bool) or not isinstance(ts, (int, float)):
                raise ValueError(f"{rid}.target_share sayısal olmalıdır.")
            ts_f = float(ts)
            if not math.isfinite(ts_f) or ts_f <= 0.0 or ts_f > 1.0:
                raise ValueError(f"{rid}.target_share (0, 1] aralığında olmalıdır (verilen: {ts_f}).")
            rule["target_share"] = ts_f

    defaults = {r["id"]: r for r in (EMERGENCY_RULES if mode == "emergency" else DEFAULT_RULES)}
    for rule in rules:
        d = defaults[rule["id"]].get("threshold")
        if d is not None and rule.get("threshold") is not None and float(rule["threshold"]) != float(d):
            _retitle(rule, float(d))
    return rules


def _tier_index_of(area_m2: float) -> int:
    if area_m2 < 5_000.0:
        return 0
    if area_m2 < 20_000.0:
        return 1
    if area_m2 < 100_000.0:
        return 2
    return 3


def compute_unit_metrics(
    *,
    pop: float | None,
    area_before_m2: float,
    area_after_m2: float,
    count_before: int,
    count_after: int,
    tier_counts_before: list[int] | tuple[int, ...],
    tier_counts_after: list[int] | tuple[int, ...],
    tier_area_m2_before: list[float] | tuple[float, ...],
    tier_area_m2_after: list[float] | tuple[float, ...],
    walk_5m_pop_before: float | None,
    walk_5m_pop_after: float | None,
    walk_10m_pop_before: float | None,
    walk_10m_pop_after: float | None,
    euclid_300m_pop_before: float | None,
    euclid_300m_pop_after: float | None,
    rules_by_id: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Compute all standards metrics, deficits, compliance flags and tier ratios for one unit.

    Missing or zero population -> ``None`` ("Veri yok") for all per-capita,
    deficit, compliance, proximity share, and population-per-ha outputs.
    """
    valid_pop = pop is not None and math.isfinite(pop) and pop > 0.0
    pop_val = float(pop) if valid_pop else None

    m2_b = float(area_before_m2 / pop_val) if valid_pop else None
    m2_a = float(area_after_m2 / pop_val) if valid_pop else None
    m2_d = (m2_a - m2_b) if (m2_a is not None and m2_b is not None) else None

    out: dict[str, Any] = {
        "pop": pop_val,
        "park_count_before": int(count_before),
        "park_count_after": int(count_after),
        "park_count_delta": int(count_after - count_before),
        "park_area_m2_before": float(area_before_m2),
        "park_area_m2_after": float(area_after_m2),
        "park_area_m2_delta": float(area_after_m2 - area_before_m2),
        "m2_per_person_before": m2_b,
        "m2_per_person_after": m2_a,
        "m2_per_person_delta": m2_d,
    }

    # Per-capita area rules
    for rid in ("mpyy_10", "who_9"):
        r = rules_by_id[rid]
        thr = float(r["threshold"])
        if valid_pop:
            cb = bool(m2_b >= thr)
            ca = bool(m2_a >= thr)
            db = float(max(0.0, thr * pop_val - area_before_m2))
            da = float(max(0.0, thr * pop_val - area_after_m2))
            dd = float(da - db)
        else:
            cb = ca = db = da = dd = None
        out[f"compliant_{rid}_before"] = cb
        out[f"compliant_{rid}_after"] = ca
        out[f"deficit_m2_{rid}_before"] = db
        out[f"deficit_m2_{rid}_after"] = da
        out[f"deficit_m2_{rid}_delta"] = dd

    # Proximity rules
    prox_inputs = (
        ("walk_5m", walk_5m_pop_before, walk_5m_pop_after),
        ("walk_10m", walk_10m_pop_before, walk_10m_pop_after),
        ("euclid_300m", euclid_300m_pop_before, euclid_300m_pop_after),
    )
    for rid, pb, pa in prox_inputs:
        r = rules_by_id[rid]
        target = float(r["target_share"])
        if valid_pop and pb is not None and pa is not None:
            sb = float(pb / pop_val)
            sa = float(pa / pop_val)
            d_pp = float((sa - sb) * 100.0)
            cb = bool(sb >= target)
            ca = bool(sa >= target)
        else:
            sb = sa = d_pp = cb = ca = None
        out[f"{rid}_share_before"] = sb
        out[f"{rid}_share_after"] = sa
        out[f"{rid}_share_delta_pp"] = d_pp
        out[f"compliant_{rid}_before"] = cb
        out[f"compliant_{rid}_after"] = ca

    # 3-30-300 missing tree components: explicitly Veri yok (None), never 0
    out["rule_3_trees_before"] = None
    out["rule_3_trees_after"] = None
    out["rule_30_canopy_before"] = None
    out["rule_30_canopy_after"] = None

    # Combined compliance across enabled, data-available compliance rules
    compliance_ids = ("mpyy_10", "who_9", "walk_5m", "walk_10m", "euclid_300m")
    active_ids = [rid for rid in compliance_ids if rules_by_id[rid]["enabled"]]
    if not valid_pop or not active_ids:
        out["compliant_all_before"] = None
        out["compliant_all_after"] = None
        out["rules_met_before"] = None
        out["rules_met_after"] = None
        out["rules_evaluated"] = len(active_ids) if valid_pop else 0
    else:
        met_b = sum(1 for rid in active_ids if out[f"compliant_{rid}_before"])
        met_a = sum(1 for rid in active_ids if out[f"compliant_{rid}_after"])
        out["compliant_all_before"] = bool(met_b == len(active_ids))
        out["compliant_all_after"] = bool(met_a == len(active_ids))
        out["rules_met_before"] = int(met_b)
        out["rules_met_after"] = int(met_a)
        out["rules_evaluated"] = int(len(active_ids))

    # Minimum park size tiers
    for idx, tier in enumerate(SIZE_TIERS):
        k = tier["key"]
        cb = int(tier_counts_before[idx])
        ca = int(tier_counts_after[idx])
        ha_b = float(tier_area_m2_before[idx]) / 10_000.0
        ha_a = float(tier_area_m2_after[idx]) / 10_000.0
        out[f"tier_{k}_count_before"] = cb
        out[f"tier_{k}_count_after"] = ca
        out[f"tier_{k}_area_ha_before"] = ha_b
        out[f"tier_{k}_area_ha_after"] = ha_a
        out[f"tier_{k}_pop_per_ha_before"] = float(pop_val / ha_b) if (valid_pop and ha_b > 0.0) else None
        out[f"tier_{k}_pop_per_ha_after"] = float(pop_val / ha_a) if (valid_pop and ha_a > 0.0) else None

    return out


def compute_emergency_unit_metrics(
    *,
    pop: float | None,
    assembly_m2_before: float | None,
    assembly_m2_after: float | None,
    capacity_before: float | None,
    capacity_after: float | None,
    sites_before: int,
    sites_after: int,
    zero_capacity_sites: int,
    ewalk_5m_pop_before: float | None,
    ewalk_5m_pop_after: float | None,
    ewalk_10m_pop_before: float | None,
    ewalk_10m_pop_after: float | None,
    rules_by_id: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Emergency (afet) standards metrics for one unit.

    ``assembly_m2_*`` is usable assembly area (m²). A unit with population and no
    sites has 0 m² (a real zero: no usable capacity). Missing/zero population or a
    missing area -> ``None`` ("Veri yok") for per-capita, deficit and compliance.
    """
    valid_pop = pop is not None and math.isfinite(pop) and pop > 0.0
    pop_val = float(pop) if valid_pop else None
    a_b = _f(assembly_m2_before)
    a_a = _f(assembly_m2_after)
    m2_b = float(a_b / pop_val) if (valid_pop and a_b is not None) else None
    m2_a = float(a_a / pop_val) if (valid_pop and a_a is not None) else None
    k_b = _f(capacity_before)
    k_a = _f(capacity_after)
    out: dict[str, Any] = {
        "pop": pop_val,
        "site_count_before": int(sites_before),
        "site_count_after": int(sites_after),
        "site_count_delta": int(sites_after - sites_before),
        "zero_capacity_sites": int(zero_capacity_sites),
        "capacity_persons_before": k_b,
        "capacity_persons_after": k_a,
        "capacity_persons_delta": (k_a - k_b) if (k_a is not None and k_b is not None) else None,
        "assembly_m2_before": a_b,
        "assembly_m2_after": a_a,
        "assembly_m2_delta": (a_a - a_b) if (a_a is not None and a_b is not None) else None,
        "assembly_m2_per_person_before": m2_b,
        "assembly_m2_per_person_after": m2_a,
        "assembly_m2_per_person_delta": (m2_a - m2_b) if (m2_a is not None and m2_b is not None) else None,
    }
    for rid in EMERGENCY_AREA_RULES:
        thr = float(rules_by_id[rid]["threshold"])
        if m2_b is not None and m2_a is not None:
            cb, ca = bool(m2_b >= thr), bool(m2_a >= thr)
            db = float(max(0.0, thr * pop_val - a_b))
            da = float(max(0.0, thr * pop_val - a_a))
            dd = float(da - db)
        else:
            cb = ca = db = da = dd = None
        out[f"compliant_{rid}_before"] = cb
        out[f"compliant_{rid}_after"] = ca
        out[f"deficit_m2_{rid}_before"] = db
        out[f"deficit_m2_{rid}_after"] = da
        out[f"deficit_m2_{rid}_delta"] = dd
    for rid, pb, pa in (("ewalk_5m", ewalk_5m_pop_before, ewalk_5m_pop_after),
                        ("ewalk_10m", ewalk_10m_pop_before, ewalk_10m_pop_after)):
        target = float(rules_by_id[rid]["target_share"])
        if valid_pop and pb is not None and pa is not None:
            sb, sa = float(pb / pop_val), float(pa / pop_val)
            d_pp = float((sa - sb) * 100.0)
            cb, ca = bool(sb >= target), bool(sa >= target)
        else:
            sb = sa = d_pp = cb = ca = None
        out[f"{rid}_share_before"] = sb
        out[f"{rid}_share_after"] = sa
        out[f"{rid}_share_delta_pp"] = d_pp
        out[f"compliant_{rid}_before"] = cb
        out[f"compliant_{rid}_after"] = ca
    active = [rid for rid in EMERGENCY_RULE_IDS if rules_by_id[rid]["enabled"] and rules_by_id[rid].get("in_combined")]
    evaluable = valid_pop and active and all(out[f"compliant_{rid}_before"] is not None for rid in active)
    if not evaluable:
        out["compliant_all_before"] = None
        out["compliant_all_after"] = None
        out["rules_met_before"] = None
        out["rules_met_after"] = None
        out["rules_evaluated"] = len(active) if valid_pop else 0
    else:
        met_b = sum(1 for rid in active if out[f"compliant_{rid}_before"])
        met_a = sum(1 for rid in active if out[f"compliant_{rid}_after"])
        out["compliant_all_before"] = bool(met_b == len(active))
        out["compliant_all_after"] = bool(met_a == len(active))
        out["rules_met_before"] = int(met_b)
        out["rules_met_after"] = int(met_a)
        out["rules_evaluated"] = int(len(active))
    return out


class StandardsData:
    """Lazily loaded park inventory, Euclidean baselines, and mahalle aggregation."""

    def __init__(self, thesis_root: Path, sites: Any, final_runs: Any):
        self.thesis_root = Path(thesis_root).resolve()
        self.sites = sites
        self.final_runs = final_runs
        self._lock = threading.RLock()
        self._base: dict[str, Any] | None = None
        self._ebase: dict[str, Any] | None = None
        self._warm_thread: threading.Thread | None = None
        self._warm_error: str | None = None

    def inputs(self) -> list[str]:
        return [
            "03_data_repository/02_interim/thesis_final/tf_facilities_existing_daily.parquet",
            "03_data_repository/02_interim/thesis_final/tf_demand_nodes.parquet",
            "03_data_repository/02_interim/thesis_final/tf_od_node_facility.parquet",
            "03_data_repository/02_interim/thesis_final/tf_od_node_facility_daily_extra.parquet",
            "03_data_repository/02_interim/thesis_final/tf_candidates.parquet",
            "data/paper01/a01_fur_mahalle.parquet",
        ]

    def emergency_inputs(self) -> list[str]:
        tf = "03_data_repository/02_interim/thesis_final"
        return [
            f"{tf}/tf_facilities_existing.parquet (usable_m2_S2, K_S2)",
            f"{tf}/tf_candidates.parquet (usable_m2_S2, dK_S2; create + upgrade)",
            f"{tf}/tf_demand_nodes.parquet (d_n, connector_s_mean)",
            f"{tf}/tf_od_node_facility.parquet (cost_s_N1)",
            "data/paper01/a01_fur_mahalle.parquet",
        ]

    def status(self) -> dict[str, Any]:
        base = self._base
        return {
            "ready": base is not None,
            "warming": bool(self._warm_thread and self._warm_thread.is_alive()),
            "error": self._warm_error,
            "mahalle_count": len(base["units"]) if base else 391,
            "district_count": len(base["ilces"]) if base else 11,
            "existing_parks_count": base["existing_parks_count"] if base else None,
        }

    def warm(self) -> None:
        with self._lock:
            if self._base is not None:
                return
            if self._warm_thread and self._warm_thread.is_alive():
                return

            def run() -> None:
                try:
                    self.base()
                    self.sites.pool()
                    self._warm_error = None
                except Exception as exc:  # pragma: no cover - surfaced through status()
                    self._warm_error = str(exc)

            self._warm_thread = threading.Thread(target=run, name="ext-standards-warm", daemon=True)
            self._warm_thread.start()

    def base(self) -> dict[str, Any]:
        """Build and cache baseline mahalle/park/node structures in EPSG:5253."""
        if self._base is not None:
            return self._base
        with self._lock:
            if self._base is not None:
                return self._base
            import geopandas as gpd
            import shapely

            net = self.sites.network()
            mah_fc = self.sites.mahalle_fc()
            feats = mah_fc["features"]
            units = [str(f["properties"]["unit_id"]) for f in feats]
            unit_to_ix = {u: i for i, u in enumerate(units)}
            mah_meta = [
                {
                    "unit_id": str(f["properties"]["unit_id"]),
                    "ilce_key": str(f["properties"]["ilce_key"]),
                    "mahalle_key": str(f["properties"]["mahalle_key"]),
                    "ilce_ad": _ilce_ad(f["properties"]["ilce_key"]),
                    "mahalle_ad": _mahalle_ad(f["properties"]["unit_id"]),
                    "pop_total_census": _f(f["properties"].get("pop_total")),
                }
                for f in feats
            ]
            ilces = sorted({m["ilce_key"] for m in mah_meta})
            ilce_to_ix = {k: i for i, k in enumerate(ilces)}
            unit_ilce_ix = np.array([ilce_to_ix[m["ilce_key"]] for m in mah_meta], dtype=np.int32)

            # Map network demand nodes (already sorted by node_id in EPSG:5253) to the 391 mahalle indices
            net_unit_names = net["units"]
            net_to_mah = np.array([unit_to_ix.get(u, -1) for u in net_unit_names], dtype=np.int32)
            node_unit_ix = net_to_mah[net["unit_codes"]]
            valid_nodes = node_unit_ix >= 0
            d = net["d"]
            pop_unit = np.bincount(node_unit_ix[valid_nodes], weights=d[valid_nodes], minlength=len(units))

            # Existing daily supply parks in EPSG:5253
            parks = gpd.read_parquet(
                self.sites._tf("tf_facilities_existing_daily.parquet"),
                columns=["facility_id", "unit_id", "ilce_key", "in_daily_supply", "net_area_m2", "geometry"],
            ).to_crs(epsg=5253)
            parks = parks[parks["in_daily_supply"].fillna(False).astype(bool)].reset_index(drop=True)
            park_areas = parks.geometry.area.to_numpy(np.float64)
            park_units = np.array([unit_to_ix.get(str(u), -1) for u in parks["unit_id"]], dtype=np.int32)
            valid_parks = park_units >= 0

            area_unit = np.bincount(park_units[valid_parks], weights=park_areas[valid_parks], minlength=len(units))
            count_unit = np.bincount(park_units[valid_parks], minlength=len(units))
            tier_count_unit = np.zeros((len(units), len(SIZE_TIERS)), dtype=np.int64)
            tier_area_unit = np.zeros((len(units), len(SIZE_TIERS)), dtype=np.float64)
            for uix, am2 in zip(park_units[valid_parks], park_areas[valid_parks]):
                t_ix = _tier_index_of(float(am2))
                tier_count_unit[int(uix), t_ix] += 1
                tier_area_unit[int(uix), t_ix] += float(am2)

            # Exact Euclidean distance from every demand node to nearest daily park polygon edge (EPSG:5253)
            node_pts = shapely.points(net["xy"])
            park_geoms = parks.geometry.to_numpy()
            if len(park_geoms):
                ptree = shapely.STRtree(park_geoms)
                nearest_ix = ptree.nearest(node_pts)
                euclid_base_m = shapely.distance(node_pts, park_geoms[nearest_ix]).astype(np.float64)
            else:
                euclid_base_m = np.full(len(node_pts), np.inf, dtype=np.float64)

            self._base = {
                "units": units,
                "unit_to_ix": unit_to_ix,
                "mah_meta": mah_meta,
                "ilces": ilces,
                "ilce_to_ix": ilce_to_ix,
                "unit_ilce_ix": unit_ilce_ix,
                "node_unit_ix": node_unit_ix,
                "valid_nodes": valid_nodes,
                "node_pts": node_pts,
                "pop_unit": pop_unit,
                "area_unit": area_unit,
                "count_unit": count_unit,
                "tier_count_unit": tier_count_unit,
                "tier_area_unit": tier_area_unit,
                "euclid_base_m": euclid_base_m,
                "existing_parks_count": int(len(parks)),
            }
            return self._base

    # ------------------------------------------------------------ portfolio lookup
    def _portfolio_candidates(self, run_id: str, solution_id: str) -> tuple[list[str], dict[str, Any]]:
        from engine.final_runs import FinalRunNotFound

        try:
            run = self.final_runs.get(run_id)
        except FinalRunNotFound as exc:
            raise StandardsNotFound(f"Yayımlanmış koşu bulunamadı: {run_id}") from exc
        sol = next(
            (s for s in run.contract["pareto_front"]["solutions"] if s["solution_id"] == solution_id),
            None,
        )
        if sol is None:
            raise StandardsNotFound(f"Koşuda böyle bir çözüm bulunamadı: {solution_id}")
        ids = [str(i["candidate_id"]) for i in sol.get("selected_interventions") or []]
        meta = {
            "run_id": run_id,
            "run_title": run.contract.get("title"),
            "solution_id": solution_id,
            "n_selected": len(ids),
            "research_result_ready": bool(run.contract.get("research_result_ready")),
        }
        return ids, meta

    # ------------------------------------------------------------ evaluation
    def evaluate(
        self,
        *,
        scale: str = "mahalle",
        run_id: str | None = None,
        solution_id: str | None = None,
        rules: str | dict[str, Any] | list[dict[str, Any]] | None = None,
        mode: str = "daily",
        include_geometry: bool = True,
    ) -> dict[str, Any]:
        if scale not in ("mahalle", "ilce"):
            raise ValueError("scale 'mahalle' veya 'ilce' olmalıdır.")
        if mode not in MODES or mode not in STANDARDS_MODES:
            raise ValueError("mode 'daily' veya 'emergency' olmalıdır.")
        if bool(run_id) != bool(solution_id):
            raise ValueError("run_id ve solution_id birlikte verilmelidir (veya ikisi de boş bırakılmalıdır).")
        if mode == "emergency":
            return self._evaluate_emergency(
                scale=scale, run_id=run_id, solution_id=solution_id, rules=rules, include_geometry=include_geometry
            )

        parsed_rules = parse_rules(rules)
        rules_by_id = {r["id"]: r for r in parsed_rules}
        base = self.base()
        net = self.sites.network()
        d = net["d"]
        col, _ = MODES[mode]
        walk_before = net["baseline"][mode]
        euclid_before = base["euclid_base_m"]

        walk_after = walk_before.copy()
        euclid_after = euclid_before.copy()

        n_units = len(base["units"])
        area_after_unit = base["area_unit"].copy()
        count_after_unit = base["count_unit"].copy()
        tier_count_after = base["tier_count_unit"].copy()
        tier_area_after = base["tier_area_unit"].copy()

        portfolio_meta: dict[str, Any] = {
            "portfolio_applied": False,
            "run_id": None,
            "solution_id": None,
            "n_selected": 0,
            "n_create": 0,
            "n_upgrade": 0,
            "added_area_m2": 0.0,
            "unrouted_ids": [],
            "unknown_ids": [],
        }

        if run_id and solution_id:
            cand_ids, p_info = self._portfolio_candidates(run_id, solution_id)
            pool = self.sites.pool()
            import shapely

            create_geoms = []
            n_create = 0
            n_upgrade = 0
            added_area = 0.0
            unrouted: list[str] = []
            unknown: list[str] = []

            for cid in dict.fromkeys(cand_ids):
                if cid not in pool.index:
                    unknown.append(cid)
                    continue
                row = pool.loc[cid]
                kind = str(row["candidate_type"])
                if kind == "create":
                    n_create += 1
                    geom = row.geometry
                    am2 = float(geom.area)
                    added_area += am2
                    uix = base["unit_to_ix"].get(str(row["unit_id"]), -1)
                    if uix >= 0:
                        area_after_unit[uix] += am2
                        count_after_unit[uix] += 1
                        t_ix = _tier_index_of(am2)
                        tier_count_after[uix, t_ix] += 1
                        tier_area_after[uix, t_ix] += am2
                    create_geoms.append(geom)
                elif kind == "upgrade":
                    # Upgrade candidates add capacity, NOT area or park count.
                    n_upgrade += 1

                if kind in ("create", "upgrade"):
                    od_rows = self.sites._rows_of(cid, col)
                    if od_rows is None:
                        unrouted.append(cid)
                    else:
                        np.minimum.at(walk_after, od_rows[0], od_rows[1])

            if create_geoms:
                c_arr = np.asarray(create_geoms, dtype=object)
                c_tree = shapely.STRtree(c_arr)
                nearest_c = c_tree.nearest(base["node_pts"])
                c_dist = shapely.distance(base["node_pts"], c_arr[nearest_c]).astype(np.float64)
                euclid_after = np.minimum(euclid_after, c_dist)

            portfolio_meta = {
                "portfolio_applied": True,
                **p_info,
                "n_create": n_create,
                "n_upgrade": n_upgrade,
                "added_area_m2": float(added_area),
                "unrouted_ids": unrouted,
                "unknown_ids": unknown,
            }

        # Proximity counts per mahalle
        vn = base["valid_nodes"]
        nui = base["node_unit_ix"][vn]
        dn = d[vn]

        def prox_pop(arr: np.ndarray, thr: float) -> np.ndarray:
            return np.bincount(nui, weights=dn * (arr[vn] <= thr), minlength=n_units)

        w5_thr = float(rules_by_id["walk_5m"]["threshold"])
        w10_thr = float(rules_by_id["walk_10m"]["threshold"])
        e300_thr = float(rules_by_id["euclid_300m"]["threshold"])

        w5_b = prox_pop(walk_before, w5_thr)
        w5_a = prox_pop(walk_after, w5_thr)
        w10_b = prox_pop(walk_before, w10_thr)
        w10_a = prox_pop(walk_after, w10_thr)
        e300_b = prox_pop(euclid_before, e300_thr)
        e300_a = prox_pop(euclid_after, e300_thr)

        mahalle_rows: list[dict[str, Any]] = []
        for i, meta in enumerate(base["mah_meta"]):
            pop_val = float(base["pop_unit"][i])
            has_pop = pop_val > 0.0
            metrics = compute_unit_metrics(
                pop=pop_val if has_pop else None,
                area_before_m2=float(base["area_unit"][i]),
                area_after_m2=float(area_after_unit[i]),
                count_before=int(base["count_unit"][i]),
                count_after=int(count_after_unit[i]),
                tier_counts_before=base["tier_count_unit"][i],
                tier_counts_after=tier_count_after[i],
                tier_area_m2_before=base["tier_area_unit"][i],
                tier_area_m2_after=tier_area_after[i],
                walk_5m_pop_before=float(w5_b[i]) if has_pop else None,
                walk_5m_pop_after=float(w5_a[i]) if has_pop else None,
                walk_10m_pop_before=float(w10_b[i]) if has_pop else None,
                walk_10m_pop_after=float(w10_a[i]) if has_pop else None,
                euclid_300m_pop_before=float(e300_b[i]) if has_pop else None,
                euclid_300m_pop_after=float(e300_a[i]) if has_pop else None,
                rules_by_id=rules_by_id,
            )
            mahalle_rows.append({**meta, **metrics})

        # Aggregate to districts (exact sums of mahalles)
        n_ilce = len(base["ilces"])
        ui_ix = base["unit_ilce_ix"]
        ilce_rows: list[dict[str, Any]] = []
        for d_ix, ilce_key in enumerate(base["ilces"]):
            m_mask = ui_ix == d_ix
            pop_d = float(base["pop_unit"][m_mask].sum())
            has_pop = pop_d > 0.0
            m_indices = np.nonzero(m_mask)[0]
            d_sums = _deficit_sums([mahalle_rows[j] for j in m_indices], ("mpyy_10", "who_9"))
            metrics = compute_unit_metrics(
                pop=pop_d if has_pop else None,
                area_before_m2=float(base["area_unit"][m_mask].sum()),
                area_after_m2=float(area_after_unit[m_mask].sum()),
                count_before=int(base["count_unit"][m_mask].sum()),
                count_after=int(count_after_unit[m_mask].sum()),
                tier_counts_before=base["tier_count_unit"][m_mask].sum(axis=0),
                tier_counts_after=tier_count_after[m_mask].sum(axis=0),
                tier_area_m2_before=base["tier_area_unit"][m_mask].sum(axis=0),
                tier_area_m2_after=tier_area_after[m_mask].sum(axis=0),
                walk_5m_pop_before=float(w5_b[m_mask].sum()) if has_pop else None,
                walk_5m_pop_after=float(w5_a[m_mask].sum()) if has_pop else None,
                walk_10m_pop_before=float(w10_b[m_mask].sum()) if has_pop else None,
                walk_10m_pop_after=float(w10_a[m_mask].sum()) if has_pop else None,
                euclid_300m_pop_before=float(e300_b[m_mask].sum()) if has_pop else None,
                euclid_300m_pop_after=float(e300_a[m_mask].sum()) if has_pop else None,
                rules_by_id=rules_by_id,
            )
            ilce_rows.append(
                {
                    "ilce_key": ilce_key,
                    "ilce_ad": _ilce_ad(ilce_key),
                    "mahalle_count": int(m_mask.sum()),
                    "populated_mahalle_count": int(sum(1 for j in m_indices if mahalle_rows[j]["pop"])),
                    **d_sums,
                    **metrics,
                }
            )

        # FUR totals (exact sum across all 11 districts / 391 mahalles)
        fur_pop = float(base["pop_unit"].sum())
        fur_has_pop = fur_pop > 0.0
        fur_metrics = compute_unit_metrics(
            pop=fur_pop if fur_has_pop else None,
            area_before_m2=float(base["area_unit"].sum()),
            area_after_m2=float(area_after_unit.sum()),
            count_before=int(base["count_unit"].sum()),
            count_after=int(count_after_unit.sum()),
            tier_counts_before=base["tier_count_unit"].sum(axis=0),
            tier_counts_after=tier_count_after.sum(axis=0),
            tier_area_m2_before=base["tier_area_unit"].sum(axis=0),
            tier_area_m2_after=tier_area_after.sum(axis=0),
            walk_5m_pop_before=float(w5_b.sum()) if fur_has_pop else None,
            walk_5m_pop_after=float(w5_a.sum()) if fur_has_pop else None,
            walk_10m_pop_before=float(w10_b.sum()) if fur_has_pop else None,
            walk_10m_pop_after=float(w10_a.sum()) if fur_has_pop else None,
            euclid_300m_pop_before=float(e300_b.sum()) if fur_has_pop else None,
            euclid_300m_pop_after=float(e300_a.sum()) if fur_has_pop else None,
            rules_by_id=rules_by_id,
        )
        daily_ids = ("mpyy_10", "who_9", "walk_5m", "walk_10m", "euclid_300m")
        compliance_counts = _compliance_counts(
            mahalle_rows, daily_ids, rules_by_id, sum(1 for rid in daily_ids if rules_by_id[rid]["enabled"])
        )

        fur_totals = {
            "mahalle_count": len(mahalle_rows),
            "populated_mahalle_count": sum(1 for r in mahalle_rows if r["pop"] is not None),
            "district_count": n_ilce,
            **_deficit_sums(mahalle_rows, ("mpyy_10", "who_9")),
            "compliance_counts": compliance_counts,
            **fur_metrics,
        }

        mpyy_on = bool(rules_by_id["mpyy_10"]["enabled"])
        largest_deficits_mahalle = sorted(
            (r for r in mahalle_rows if r["deficit_m2_mpyy_10_after"] is not None and r["deficit_m2_mpyy_10_after"] > 0),
            key=lambda r: (-r["deficit_m2_mpyy_10_after"], r["unit_id"]),
        )[:20] if mpyy_on else []
        largest_deficits_ilce = sorted(
            (r for r in ilce_rows if r["deficit_m2_mpyy_10_after"] is not None and r["deficit_m2_mpyy_10_after"] > 0),
            key=lambda r: (-r["deficit_m2_mpyy_10_after"], r["ilce_key"]),
        ) if mpyy_on else []
        mpyy_thr = float(rules_by_id["mpyy_10"]["threshold"])

        common = {
            "scale": scale,
            "mode": mode,
            "analytic_crs": "EPSG:5253",
            "rules": parsed_rules,
            "tiers": list(SIZE_TIERS),
            "portfolio": portfolio_meta,
            "fur_totals": fur_totals,
            "largest_deficits": {
                "status": "ok" if mpyy_on else "rule_disabled",
                "rule_id": "mpyy_10",
                "threshold": mpyy_thr,
                "note_tr": (f"Betimleyici açık sıralaması (MPYY eşiği {_fmt_thr(mpyy_thr, 'tr')} m²/kişi'ye göre m² açık); "
                            "normatif öncelik sıralaması değildir." if mpyy_on else
                            "MPYY kuralı kapalı: açık sıralaması değerlendirilmedi."),
                "note_en": (f"Descriptive deficit listing (m² shortfall against the spatial plan threshold of "
                            f"{_fmt_thr(mpyy_thr, 'en')} m²/person); not a normative priority ranking." if mpyy_on else
                            "Spatial plan rule disabled: deficit listing not evaluated."),
                "mahalle": [
                    {
                        "unit_id": r["unit_id"],
                        "ilce_key": r["ilce_key"],
                        "mahalle_key": r["mahalle_key"],
                        "ilce_ad": r.get("ilce_ad"),
                        "mahalle_ad": r.get("mahalle_ad"),
                        "pop": r["pop"],
                        "m2_per_person_before": r["m2_per_person_before"],
                        "m2_per_person_after": r["m2_per_person_after"],
                        "deficit_m2_before": r["deficit_m2_mpyy_10_before"],
                        "deficit_m2_after": r["deficit_m2_mpyy_10_after"],
                    }
                    for r in largest_deficits_mahalle
                ],
                "ilce": [
                    {
                        "ilce_key": r["ilce_key"],
                        "ilce_ad": r.get("ilce_ad"),
                        "pop": r["pop"],
                        "m2_per_person_before": r["m2_per_person_before"],
                        "m2_per_person_after": r["m2_per_person_after"],
                        "deficit_m2_before": r["deficit_m2_mpyy_10_before"],
                        "deficit_m2_after": r["deficit_m2_mpyy_10_after"],
                        "mahalle_deficit_sum_after": r["mahalle_deficit_sum_mpyy_10_after"],
                    }
                    for r in largest_deficits_ilce
                ],
            },
        }

        if scale == "ilce":
            return {**common, "districts": ilce_rows}

        if not include_geometry:
            return {**common, "rows": mahalle_rows}

        mah_fc = self.sites.mahalle_fc()
        features = [
            {"type": "Feature", "geometry": feat["geometry"], "properties": row}
            for feat, row in zip(mah_fc["features"], mahalle_rows)
        ]
        return {
            **common,
            "type": "FeatureCollection",
            "crs": "EPSG:4326",
            "features": features,
        }

    # ------------------------------------------------------------ emergency (afet) mode
    def emergency_base(self) -> dict[str, Any]:
        """Usable assembly supply per mahalle (S2), candidate table and N1 node times (+ connector)."""
        if self._ebase is not None:
            return self._ebase
        with self._lock:
            if self._ebase is not None:
                return self._ebase
            import pandas as pd

            base = self.base()
            net = self.sites.network()
            sc = EMERGENCY_SCENARIO
            n_units = len(base["units"])
            ex = pd.read_parquet(
                self.sites._tf("tf_facilities_existing.parquet"),
                columns=["facility_id", "unit_id", sc["existing_col"], sc["capacity_col"]],
            )
            ux = np.array([base["unit_to_ix"].get(str(u), -1) for u in ex["unit_id"]], dtype=np.int32)
            area = pd.to_numeric(ex[sc["existing_col"]], errors="coerce").to_numpy(np.float64)
            cap = pd.to_numeric(ex[sc["capacity_col"]], errors="coerce").to_numpy(np.float64)
            known = np.isfinite(area) & np.isfinite(cap)
            ok = (ux >= 0) & known
            positive = ok & (cap > 0)
            ratio = area[positive] / cap[positive]
            m2pp_model = float(np.median(ratio)) if len(ratio) else None

            cand = pd.read_parquet(
                self.sites._tf("tf_candidates.parquet"),
                columns=["candidate_id", "candidate_type", "unit_id", sc["candidate_col"], sc["candidate_capacity_col"]],
            )
            cand_info = {
                str(cid): (str(kind), str(uid), _f(um2), _f(dk))
                for cid, kind, uid, um2, dk in zip(
                    cand["candidate_id"], cand["candidate_type"], cand["unit_id"],
                    cand[sc["candidate_col"]], cand[sc["candidate_capacity_col"]],
                )
            }

            nodes = pd.read_parquet(self.sites._tf("tf_demand_nodes.parquet"), columns=["node_id", "connector_s_mean"])
            connector = (
                nodes.drop_duplicates("node_id").set_index("node_id")["connector_s_mean"]
                .reindex(net["node_ids"]).to_numpy(np.float64)
            )
            od_before = net["baseline"]["emergency"].astype(np.float64)
            od_cap_before = np.full(len(od_before), np.inf, dtype=np.float64)
            for fid in ex["facility_id"].astype(str).to_numpy()[positive]:
                rows = self.sites._rows_of(fid, sc["cost_col"])
                if rows is not None:
                    np.minimum.at(od_cap_before, rows[0], rows[1].astype(np.float64))

            self._ebase = {
                "assembly_unit": np.bincount(ux[ok], weights=area[ok], minlength=n_units),
                "capacity_unit": np.bincount(ux[ok], weights=cap[ok], minlength=n_units),
                "sites_unit": np.bincount(ux[positive], minlength=n_units).astype(np.int64),
                "zero_unit": np.bincount(ux[ok & (cap <= 0)], minlength=n_units).astype(np.int64),
                "missing_unit": np.bincount(ux[(ux >= 0) & ~known], minlength=n_units).astype(np.int64),
                "cand": cand_info,
                "connector": connector,
                "od_before": od_before,
                "od_cap_before": od_cap_before,
                "meta": {
                    "existing_sites_total": int(len(ex)),
                    "existing_sites_with_capacity": int(positive.sum()),
                    "existing_sites_zero_capacity": int((ok & (cap <= 0)).sum()),
                    "existing_sites_missing": int(((ux >= 0) & ~known).sum()),
                    "existing_sites_unmatched_mahalle": int((ux < 0).sum()),
                    "baseline_sites_routed": int(net.get("supply_counts", {}).get("emergency", 0)),
                    "m2_per_person_model": m2pp_model,
                    "connector_nodes_missing": int(np.isnan(connector).sum()),
                },
            }
            return self._ebase

    def _run_role(self, run_id: str) -> dict[str, Any]:
        """Role (afet / gundelik) and capacity scenario of a published run, read from its contract provenance."""
        from engine.ext_crowding import CAP

        try:
            run = self.final_runs.get(run_id)
            pv = (getattr(run, "contract", None) or {}).get("provenance") or {}
        except Exception:  # noqa: BLE001 - role is descriptive only
            pv = {}
        scen = str(pv.get("scenario") or "")
        S = CAP.get(scen)
        low = str(run_id).lower()
        if S is None and "gundelik" in low:
            S = "DAILY"
        if S is not None:
            role = "gundelik" if S == "DAILY" else "afet"
        else:
            role = "afet" if "afet" in low else None
        return {
            "run_role": role,
            "run_scenario": scen or None,
            "access_threshold_s": _f(pv.get("access_threshold")),
            "scenario_matches": (S == EMERGENCY_SCENARIO["S"]) if S is not None else None,
        }

    def _evaluate_emergency(
        self,
        *,
        scale: str,
        run_id: str | None,
        solution_id: str | None,
        rules: str | dict[str, Any] | list[dict[str, Any]] | None,
        include_geometry: bool,
    ) -> dict[str, Any]:
        parsed_rules = parse_rules(rules, "emergency")
        rb = {r["id"]: r for r in parsed_rules}
        base = self.base()
        eb = self.emergency_base()
        net = self.sites.network()
        d = net["d"]
        sc = EMERGENCY_SCENARIO
        n_units = len(base["units"])

        od_after = eb["od_before"].copy()
        od_cap_after = eb["od_cap_before"].copy()
        assembly_after = eb["assembly_unit"].astype(np.float64).copy()
        capacity_after = eb["capacity_unit"].astype(np.float64).copy()
        sites_after = eb["sites_unit"].copy()

        portfolio_meta: dict[str, Any] = {
            "portfolio_applied": False,
            "run_id": None,
            "solution_id": None,
            "n_selected": 0,
            "n_create": 0,
            "n_upgrade": 0,
            "added_assembly_m2": 0.0,
            "added_capacity_persons": 0.0,
            "added_area_m2": 0.0,
            "n_zero_capacity_selected": 0,
            "missing_capacity_ids": [],
            "unrouted_ids": [],
            "unknown_ids": [],
            "run_role": None,
            "run_scenario": None,
            "scenario_matches": None,
            "access_threshold_s": None,
        }
        if run_id and solution_id:
            cand_ids, p_info = self._portfolio_candidates(run_id, solution_id)
            n_create = n_upgrade = n_zero = 0
            added_m2 = added_k = 0.0
            unrouted: list[str] = []
            unknown: list[str] = []
            missing: list[str] = []
            for cid in dict.fromkeys(cand_ids):
                info = eb["cand"].get(cid)
                if info is None:
                    unknown.append(cid)
                    continue
                kind, unit_id, um2, dk = info
                if kind not in ("create", "upgrade"):
                    continue
                if kind == "create":
                    n_create += 1
                else:
                    n_upgrade += 1
                uix = base["unit_to_ix"].get(unit_id, -1)
                if um2 is None or dk is None:
                    missing.append(cid)
                else:
                    added_m2 += um2
                    added_k += dk
                    if dk <= 0:
                        n_zero += 1
                    if uix >= 0:
                        assembly_after[uix] += um2
                        capacity_after[uix] += dk
                        if dk > 0:
                            sites_after[uix] += 1
                rows = self.sites._rows_of(cid, sc["cost_col"])
                if rows is None:
                    unrouted.append(cid)
                else:
                    np.minimum.at(od_after, rows[0], rows[1].astype(np.float64))
                    if dk is not None and dk > 0:
                        np.minimum.at(od_cap_after, rows[0], rows[1].astype(np.float64))
            portfolio_meta = {
                **portfolio_meta,
                "portfolio_applied": True,
                **p_info,
                **self._run_role(run_id),
                "n_create": n_create,
                "n_upgrade": n_upgrade,
                "added_assembly_m2": float(added_m2),
                "added_capacity_persons": float(added_k),
                "added_area_m2": float(added_m2),
                "n_zero_capacity_selected": n_zero,
                "missing_capacity_ids": missing,
                "unrouted_ids": unrouted,
                "unknown_ids": unknown,
            }

        # Node walking time on N1 = OD cost + connector (allocation cost convention)
        con = eb["connector"]
        t_b = eb["od_before"] + con
        t_a = od_after + con
        tc_b = eb["od_cap_before"] + con
        tc_a = od_cap_after + con

        vn = base["valid_nodes"]
        nui = base["node_unit_ix"][vn]
        dn = d[vn]

        def prox_pop(arr: np.ndarray, thr: float) -> np.ndarray:
            with np.errstate(invalid="ignore"):
                hit = np.nan_to_num(arr[vn], nan=np.inf) <= thr
            return np.bincount(nui, weights=dn * hit, minlength=n_units)

        thr5 = float(rb["ewalk_5m"]["threshold"])
        thr10 = float(rb["ewalk_10m"]["threshold"])
        w5_b, w5_a = prox_pop(t_b, thr5), prox_pop(t_a, thr5)
        w10_b, w10_a = prox_pop(t_b, thr10), prox_pop(t_a, thr10)

        def unit_area(arr: np.ndarray, idx: Any) -> float | None:
            # an existing site with unknown usable area makes the unit total unknown (never zero-filled)
            if int(np.asarray(eb["missing_unit"][idx]).sum()) > 0:
                return None
            return float(np.asarray(arr[idx]).sum())

        def metrics_for(idx: Any, pop_v: float) -> dict[str, Any]:
            has_pop = pop_v > 0.0
            return compute_emergency_unit_metrics(
                pop=pop_v if has_pop else None,
                assembly_m2_before=unit_area(eb["assembly_unit"], idx),
                assembly_m2_after=unit_area(assembly_after, idx),
                capacity_before=unit_area(eb["capacity_unit"], idx),
                capacity_after=unit_area(capacity_after, idx),
                sites_before=int(np.asarray(eb["sites_unit"][idx]).sum()),
                sites_after=int(np.asarray(sites_after[idx]).sum()),
                zero_capacity_sites=int(np.asarray(eb["zero_unit"][idx]).sum()),
                ewalk_5m_pop_before=float(np.asarray(w5_b[idx]).sum()) if has_pop else None,
                ewalk_5m_pop_after=float(np.asarray(w5_a[idx]).sum()) if has_pop else None,
                ewalk_10m_pop_before=float(np.asarray(w10_b[idx]).sum()) if has_pop else None,
                ewalk_10m_pop_after=float(np.asarray(w10_a[idx]).sum()) if has_pop else None,
                rules_by_id=rb,
            )

        mahalle_rows: list[dict[str, Any]] = []
        for i, meta in enumerate(base["mah_meta"]):
            mahalle_rows.append({**meta, **metrics_for(i, float(base["pop_unit"][i]))})

        def deficit_sums(rows: list[dict[str, Any]]) -> dict[str, Any]:
            # unknown usable area in any populated mahalle -> sum is None ("Veri yok"), never zero-filled
            return _deficit_sums(rows, EMERGENCY_AREA_RULES)

        ui_ix = base["unit_ilce_ix"]
        ilce_rows: list[dict[str, Any]] = []
        for d_ix, ilce_key in enumerate(base["ilces"]):
            m_mask = ui_ix == d_ix
            m_idx = np.nonzero(m_mask)[0]
            sub = [mahalle_rows[j] for j in m_idx]
            ilce_rows.append({
                "ilce_key": ilce_key,
                "ilce_ad": _ilce_ad(ilce_key),
                "mahalle_count": int(m_mask.sum()),
                "populated_mahalle_count": int(sum(1 for r in sub if r["pop"])),
                **deficit_sums(sub),
                **metrics_for(m_mask, float(base["pop_unit"][m_mask].sum())),
            })

        all_mask = np.ones(n_units, dtype=bool)
        fur_metrics = metrics_for(all_mask, float(base["pop_unit"].sum()))
        compliance_counts = _compliance_counts(
            mahalle_rows, EMERGENCY_RULE_IDS, rb,
            sum(1 for rid in EMERGENCY_RULE_IDS if rb[rid]["enabled"] and rb[rid].get("in_combined")),
        )

        d_valid = d[vn]
        d_tot = float(d_valid.sum())

        def share(arr: np.ndarray, thr: float) -> float | None:
            if d_tot <= 0:
                return None
            hit = np.nan_to_num(arr[vn], nan=np.inf) <= thr
            return float((d_valid * hit).sum() / d_tot)

        cap_only = {
            "note_tr": "Yalnız kullanılabilir kapasitesi > 0 olan sitelere (ve portföyde dK_S2 > 0 adaylara) göre yürüyüş payı; karşılaştırma içindir.",
            "note_en": "Walking share counting only sites with usable capacity > 0 (and portfolio candidates with dK_S2 > 0); for comparison.",
            "ewalk_5m_share_before": share(tc_b, thr5),
            "ewalk_5m_share_after": share(tc_a, thr5),
            "ewalk_10m_share_before": share(tc_b, thr10),
            "ewalk_10m_share_after": share(tc_a, thr10),
        }
        fur_totals = {
            "mahalle_count": len(mahalle_rows),
            "populated_mahalle_count": sum(1 for r in mahalle_rows if r["pop"] is not None),
            "district_count": len(base["ilces"]),
            **deficit_sums(mahalle_rows),
            "compliance_counts": compliance_counts,
            "proximity_capacity_sites_only": cap_only,
            "run_access_threshold": (
                {
                    "threshold_s": float(portfolio_meta["access_threshold_s"]),
                    "share_before": share(t_b, float(portfolio_meta["access_threshold_s"])),
                    "share_after": share(t_a, float(portfolio_meta["access_threshold_s"])),
                    "note_tr": "Koşunun model erişim eşiği (sözleşme provenance.access_threshold) ile N1 + bağlantı süresi payı.",
                    "note_en": "Share within the run's model access threshold (contract provenance.access_threshold), N1 + connector.",
                }
                if portfolio_meta.get("access_threshold_s")
                else None
            ),
            **fur_metrics,
        }

        def ld_item(r: dict[str, Any], with_mah: bool) -> dict[str, Any]:
            item = {
                "ilce_key": r["ilce_key"],
                "ilce_ad": r.get("ilce_ad"),
                "pop": r["pop"],
                "m2_per_person_before": r["assembly_m2_per_person_before"],
                "m2_per_person_after": r["assembly_m2_per_person_after"],
                "deficit_m2_before": r["deficit_m2_afad_1_5_before"],
                "deficit_m2_after": r["deficit_m2_afad_1_5_after"],
            }
            if with_mah:
                item.update({"unit_id": r["unit_id"], "mahalle_key": r["mahalle_key"], "mahalle_ad": r.get("mahalle_ad")})
            else:
                item["mahalle_deficit_sum_after"] = r["mahalle_deficit_sum_afad_1_5_after"]
            return item

        key_after = "deficit_m2_afad_1_5_after"
        a15_on = bool(rb["afad_1_5"]["enabled"])
        a15_thr = float(rb["afad_1_5"]["threshold"])
        ld_m = sorted((r for r in mahalle_rows if (r[key_after] or 0) > 0), key=lambda r: (-r[key_after], r["unit_id"]))[:20] if a15_on else []
        ld_i = sorted((r for r in ilce_rows if (r[key_after] or 0) > 0), key=lambda r: (-r[key_after], r["ilce_key"])) if a15_on else []

        em = eb["meta"]
        common = {
            "scale": scale,
            "mode": "emergency",
            "analytic_crs": "EPSG:5253",
            "rules": parsed_rules,
            "tiers": [],
            "portfolio": portfolio_meta,
            "fur_totals": fur_totals,
            "emergency": {
                "scenario": sc["scenario"],
                "capacity_scenario": sc["S"],
                "usable_area_column": sc["existing_col"],
                "usable_area_source_tr": sc["usable_area_source_tr"],
                "usable_area_source_en": sc["usable_area_source_en"],
                "m2_per_person_model": em["m2_per_person_model"],
                "network": sc["network"],
                "cost_column": sc["cost_col"],
                "connector_column": "tf_demand_nodes.connector_s_mean",
                "connector_added": True,
                **em,
            },
            "largest_deficits": {
                "status": "ok" if a15_on else "rule_disabled",
                "rule_id": "afad_1_5",
                "threshold": a15_thr,
                "note_tr": (f"Betimleyici açık sıralaması ({_fmt_thr(a15_thr, 'tr')} m²/kişi toplanma eşiğine göre m² açık); "
                            "normatif öncelik sıralaması değildir." if a15_on else
                            "Toplanma alanı kuralı (afad_1_5) kapalı: açık sıralaması değerlendirilmedi."),
                "note_en": (f"Descriptive deficit listing (m² shortfall against the {_fmt_thr(a15_thr, 'en')} m²/person assembly "
                            "threshold); not a normative priority ranking." if a15_on else
                            "Assembly-area rule (afad_1_5) disabled: deficit listing not evaluated."),
                "mahalle": [ld_item(r, True) for r in ld_m],
                "ilce": [ld_item(r, False) for r in ld_i],
            },
        }
        if scale == "ilce":
            return {**common, "districts": ilce_rows}
        if not include_geometry:
            return {**common, "rows": mahalle_rows}
        mah_fc = self.sites.mahalle_fc()
        features = [
            {"type": "Feature", "geometry": feat["geometry"], "properties": row}
            for feat, row in zip(mah_fc["features"], mahalle_rows)
        ]
        return {**common, "type": "FeatureCollection", "crs": "EPSG:4326", "features": features}

    def summary(
        self,
        *,
        run_id: str | None = None,
        solution_id: str | None = None,
        rules: str | dict[str, Any] | list[dict[str, Any]] | None = None,
        mode: str = "daily",
    ) -> dict[str, Any]:
        res = self.evaluate(
            scale="ilce",
            run_id=run_id,
            solution_id=solution_id,
            rules=rules,
            mode=mode,
            include_geometry=False,
        )
        return {
            "mode": res["mode"],
            "analytic_crs": res["analytic_crs"],
            "rules": res["rules"],
            "tiers": res["tiers"],
            "portfolio": res["portfolio"],
            "fur_totals": res["fur_totals"],
            "districts": res["districts"],
            "largest_deficits": res["largest_deficits"],
        }


def evaluation_to_csv(result: dict[str, Any]) -> str:
    """Serialize mahalle or district evaluation rows to UTF-8 BOM CSV (empty cell = Veri yok)."""
    scale = result.get("scale", "mahalle")
    if scale == "ilce":
        rows = result.get("districts") or []
        id_cols = ["ilce_key", "mahalle_count", "populated_mahalle_count"]
    else:
        if "features" in result:
            rows = [f["properties"] for f in result["features"]]
        else:
            rows = result.get("rows") or []
        id_cols = ["unit_id", "ilce_key", "mahalle_key", "pop_total_census"]

    if result.get("mode") == "emergency":
        cols = id_cols + [
            "pop", "site_count_before", "site_count_after", "site_count_delta", "zero_capacity_sites",
            "capacity_persons_before", "capacity_persons_after", "capacity_persons_delta",
            "assembly_m2_before", "assembly_m2_after", "assembly_m2_delta",
            "assembly_m2_per_person_before", "assembly_m2_per_person_after", "assembly_m2_per_person_delta",
        ]
        for rid in EMERGENCY_AREA_RULES:
            cols += [f"compliant_{rid}_before", f"compliant_{rid}_after",
                     f"deficit_m2_{rid}_before", f"deficit_m2_{rid}_after", f"deficit_m2_{rid}_delta"]
        for rid in EMERGENCY_PROX_RULES:
            cols += [f"{rid}_share_before", f"{rid}_share_after", f"{rid}_share_delta_pp",
                     f"compliant_{rid}_before", f"compliant_{rid}_after"]
        cols += ["compliant_all_before", "compliant_all_after"]
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(cols)
        for row in rows:
            writer.writerow(["" if row.get(c) is None else row.get(c) for c in cols])
        return "﻿" + buf.getvalue()

    metric_cols = [
        "pop",
        "park_count_before",
        "park_count_after",
        "park_count_delta",
        "park_area_m2_before",
        "park_area_m2_after",
        "park_area_m2_delta",
        "m2_per_person_before",
        "m2_per_person_after",
        "m2_per_person_delta",
        "compliant_mpyy_10_before",
        "compliant_mpyy_10_after",
        "deficit_m2_mpyy_10_before",
        "deficit_m2_mpyy_10_after",
        "deficit_m2_mpyy_10_delta",
        "compliant_who_9_before",
        "compliant_who_9_after",
        "deficit_m2_who_9_before",
        "deficit_m2_who_9_after",
        "deficit_m2_who_9_delta",
        "walk_5m_share_before",
        "walk_5m_share_after",
        "walk_5m_share_delta_pp",
        "compliant_walk_5m_before",
        "compliant_walk_5m_after",
        "walk_10m_share_before",
        "walk_10m_share_after",
        "walk_10m_share_delta_pp",
        "compliant_walk_10m_before",
        "compliant_walk_10m_after",
        "euclid_300m_share_before",
        "euclid_300m_share_after",
        "euclid_300m_share_delta_pp",
        "compliant_euclid_300m_before",
        "compliant_euclid_300m_after",
        "compliant_all_before",
        "compliant_all_after",
        "rule_3_trees_before",
        "rule_30_canopy_before",
    ]
    tier_cols: list[str] = []
    for t in SIZE_TIERS:
        k = t["key"]
        tier_cols.extend(
            [
                f"tier_{k}_count_before",
                f"tier_{k}_count_after",
                f"tier_{k}_area_ha_before",
                f"tier_{k}_area_ha_after",
                f"tier_{k}_pop_per_ha_before",
                f"tier_{k}_pop_per_ha_after",
            ]
        )
    cols = id_cols + metric_cols + tier_cols
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(cols)
    for row in rows:
        writer.writerow(["" if row.get(c) is None else row.get(c) for c in cols])
    return "\ufeff" + buf.getvalue()
