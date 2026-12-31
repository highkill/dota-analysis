"""OpenDota JSON normalizer into `RawMatchBundle` (Module 1)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from src.ingestion.models import DataTier, RawMatchBundle, RawPlayerRecord
from src.opendota_client import OpenDotaClient
from src.sync_service import build_constants_context


class OpenDotaIngestor:
    def __init__(
        self,
        client: Optional[OpenDotaClient] = None,
        constants_ctx: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.client = client or OpenDotaClient()
        self._constants_ctx = constants_ctx

    @property
    def constants_ctx(self) -> Dict[str, Any]:
        if self._constants_ctx is None:
            self._constants_ctx = build_constants_context(self.client)
        return self._constants_ctx

    def normalize_match_json(
        self,
        detail: Dict[str, Any],
        summary_fallback: Optional[Dict[str, Any]] = None,
        account_id_for_fallback: Optional[int] = None,
    ) -> RawMatchBundle:
        ctx = self.constants_ctx
        patches_map: Dict[int, str] = ctx.get("patches_map", {})
        heroes_map: Dict[int, Dict[str, Any]] = ctx.get("heroes_map", {})
        item_ids_map: Dict[int, str] = ctx.get("item_ids_map", {})

        players_json = detail.get("players") or []
        has_parsed = bool(
            detail.get("version") is not None
            or any(isinstance(p.get("lh_t"), list) and len(p.get("lh_t") or []) > 2 for p in players_json)
            or any(isinstance(p.get("purchase_log"), list) for p in players_json)
        )
        tier = DataTier.L2_PARSED if has_parsed else DataTier.L1_BASIC

        players: List[RawPlayerRecord] = []
        for idx, p in enumerate(players_json):
            pslot = int(p.get("player_slot", idx if idx < 5 else 128 + idx - 5))
            acc_id = p.get("account_id")
            if (
                acc_id is None
                and summary_fallback is not None
                and account_id_for_fallback is not None
                and summary_fallback.get("player_slot") == pslot
            ):
                acc_id = account_id_for_fallback

            hid = int(p.get("hero_id") or 0)
            h_npc = (heroes_map.get(hid) or {}).get("name", "")
            final_items: List[str] = []
            for sk in ("item_0", "item_1", "item_2", "item_3", "item_4", "item_5", "item_neutral"):
                iid = p.get(sk)
                if iid and int(iid) in item_ids_map:
                    final_items.append(item_ids_map[int(iid)])

            party_sz = p.get("party_size")
            if party_sz is None and summary_fallback and acc_id == account_id_for_fallback:
                party_sz = summary_fallback.get("party_size")

            norm_slot = pslot if pslot < 5 else (pslot - 123 if 128 <= pslot <= 132 else idx)
            players.append(
                RawPlayerRecord(
                    slot=norm_slot,
                    player_slot=pslot,
                    account_id=acc_id,
                    personaname=str(p.get("personaname") or ""),
                    is_radiant=(pslot < 128),
                    hero_id=hid,
                    hero_npc=h_npc,
                    hero_variant=int(p.get("hero_variant") or 0),
                    party_size=party_sz,
                    kills=int(p.get("kills") or 0),
                    deaths=int(p.get("deaths") or 0),
                    assists=int(p.get("assists") or 0),
                    gold_per_min=int(p.get("gold_per_min") or 0),
                    xp_per_min=int(p.get("xp_per_min") or 0),
                    net_worth=int(p.get("net_worth") or p.get("total_gold") or 0),
                    last_hits=int(p.get("last_hits") or 0),
                    denies=int(p.get("denies") or 0),
                    hero_damage=int(p.get("hero_damage") or 0),
                    tower_damage=int(p.get("tower_damage") or 0),
                    hero_healing=int(p.get("hero_healing") or 0),
                    stuns=round(float(p.get("stuns") or 0.0), 2),
                    level=int(p.get("level") or 1),
                    lane=p.get("lane"),
                    lane_role=p.get("lane_role"),
                    is_roaming=bool(p.get("is_roaming")),
                    obs_placed=p.get("obs_placed"),
                    sen_placed=p.get("sen_placed"),
                    obs_killed=p.get("observer_kills") if p.get("observer_kills") is not None else p.get("obs_killed"),
                    sen_killed=p.get("sentry_kills") if p.get("sentry_kills") is not None else p.get("sen_killed"),
                    camps_stacked=p.get("camps_stacked"),
                    rune_pickups=p.get("rune_pickups"),
                    teamfight_participation=p.get("teamfight_participation"),
                    lane_efficiency=p.get("lane_efficiency"),
                    final_items=final_items,
                    ability_upgrades_arr=list(p.get("ability_upgrades_arr") or []),
                    item_uses=dict(p.get("item_uses") or {}),
                    ability_uses=dict(p.get("ability_uses") or {}),
                    damage_targets=dict(p.get("damage_targets") or {}),
                    damage_taken=dict(p.get("damage_taken") or {}),
                    times=list(p.get("times") or []),
                    lh_t=list(p.get("lh_t") or []),
                    dn_t=list(p.get("dn_t") or []),
                    gold_t=list(p.get("gold_t") or []),
                    xp_t=list(p.get("xp_t") or []),
                    hero_damage_t=list(p.get("hero_damage_t") or []),
                    camps_stacked_t=list(p.get("camps_stacked_t") or []),
                    purchase_log=list(p.get("purchase_log") or []),
                    kills_log=list(p.get("kills_log") or []),
                    deaths_log=list(p.get("deaths_log") or []),
                    buyback_log=list(p.get("buyback_log") or []),
                    runes_log=list(p.get("runes_log") or []),
                    obs_log=list(p.get("obs_log") or []),
                    obs_left_log=list(p.get("obs_left_log") or []),
                    sen_log=list(p.get("sen_log") or []),
                    sen_left_log=list(p.get("sen_left_log") or []),
                    lane_pos=dict(p.get("lane_pos") or {}),
                    benchmarks=dict(p.get("benchmarks") or {}),
                )
            )

        patch_id = detail.get("patch")
        patch_name = patches_map.get(patch_id, str(patch_id) if patch_id is not None else "")
        lobby_type = detail.get("lobby_type")
        if lobby_type is None and summary_fallback:
            lobby_type = summary_fallback.get("lobby_type")
        game_mode = detail.get("game_mode")
        if game_mode is None and summary_fallback:
            game_mode = summary_fallback.get("game_mode")

        league_obj = detail.get("league") or {}
        avg_rank = detail.get("average_rank")
        if avg_rank is None and summary_fallback:
            avg_rank = summary_fallback.get("average_rank")

        return RawMatchBundle(
            match_id=int(detail["match_id"]),
            start_time=int(detail.get("start_time") or 0),
            duration=int(detail.get("duration") or 0),
            radiant_win=bool(detail.get("radiant_win")),
            patch_id=patch_id,
            patch_name=patch_name,
            lobby_type=lobby_type,
            game_mode=game_mode,
            league_id=int(detail.get("leagueid") or 0),
            league_name=str(league_obj.get("name") or ""),
            average_rank=avg_rank,
            replay_url=detail.get("replay_url"),
            data_tier=tier,
            radiant_gold_adv=list(detail.get("radiant_gold_adv") or []),
            radiant_xp_adv=list(detail.get("radiant_xp_adv") or []),
            objectives=list(detail.get("objectives") or []),
            raw_teamfights=list(detail.get("teamfights") or []),
            picks_bans=list(detail.get("picks_bans") or []),
            players=players,
        )

    def ingest_match(
        self,
        match_id: int,
        force_refresh: bool = False,
        summary_fallback: Optional[Dict[str, Any]] = None,
        account_id: Optional[int] = None,
    ) -> RawMatchBundle:
        detail = self.client.get_match_detail(match_id, force_refresh=force_refresh)
        return self.normalize_match_json(
            detail,
            summary_fallback=summary_fallback,
            account_id_for_fallback=account_id,
        )
