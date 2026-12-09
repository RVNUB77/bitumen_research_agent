from dataclasses import dataclass
from typing import Literal

Sensitivity = Literal["high", "medium", "low"]
Status = Literal["VERIFIED", "UNVERIFIED"]


@dataclass(frozen=True)
class WatchItem:
    name: str
    ticker: str | None
    group: Literal["pure_play", "psu_refiner", "road_epc"]
    sensitivity: Sensitivity
    status: Status
    note: str = ""


WATCHLIST: list[WatchItem] = [
    WatchItem("Agarwal Industrial Corp", "AGARIND.NS", "pure_play", "high", "VERIFIED"),
    WatchItem("Neptune Petrochemicals", None, "pure_play", "high", "UNVERIFIED", "Confirm NSE/BSE SME symbol"),
    WatchItem("Nexxus Petro Industries", None, "pure_play", "high", "UNVERIFIED", "Confirm NSE/BSE SME symbol"),
    WatchItem("Omnipotent Industries", "543400.BO", "pure_play", "high", "VERIFIED", "Low liquidity / lumpy sales"),
    WatchItem("Indian Oil Corp", "IOC.NS", "psu_refiner", "low", "VERIFIED", "Fuels & refining dominate"),
    WatchItem("BPCL", "BPCL.NS", "psu_refiner", "low", "VERIFIED", "Includes Tiki Tar & Shell India JV context"),
    WatchItem("HPCL", "HINDPETRO.NS", "psu_refiner", "low", "VERIFIED", "Fuels & refining dominate"),
    WatchItem("PNC Infratech", "PNCINFRA.NS", "road_epc", "medium", "VERIFIED", "Downstream paving demand"),
    WatchItem("KNR Constructions", "KNRCON.NS", "road_epc", "medium", "VERIFIED", "Downstream paving demand"),
    WatchItem("H.G. Infra Engineering", "HGINFRA.NS", "road_epc", "medium", "VERIFIED", "Downstream paving demand"),
]