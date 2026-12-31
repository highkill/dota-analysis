package coach;

import com.github.luben.zstd.ZstdInputStream;
import com.google.gson.Gson;
import skadistats.clarity.model.CombatLogEntry;
import skadistats.clarity.model.DTClass;
import skadistats.clarity.model.Entity;
import skadistats.clarity.model.FieldPath;
import skadistats.clarity.processor.entities.Entities;
import skadistats.clarity.processor.entities.OnEntityCreated;
import skadistats.clarity.processor.entities.OnEntityDeleted;
import skadistats.clarity.processor.entities.UsesEntities;
import skadistats.clarity.processor.gameevents.OnCombatLogEntry;
import skadistats.clarity.processor.reader.OnMessage;
import skadistats.clarity.processor.reader.OnTickStart;
import skadistats.clarity.processor.runner.Context;
import skadistats.clarity.processor.runner.SimpleRunner;
import skadistats.clarity.processor.stringtables.UsesStringTable;
import skadistats.clarity.source.MappedFileSource;
import skadistats.clarity.wire.dota.common.proto.DOTACombatLog.DOTA_COMBATLOG_TYPES;
import skadistats.clarity.wire.shared.common.proto.CommonNetworkBaseTypes.CNETMsg_Tick;

import java.io.BufferedInputStream;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.FileWriter;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;
import java.util.function.Predicate;

public class TraceMain {

    private static final int SCHEMA_VERSION = 5;

    private static final String SINGLETON_CLASSES =
            "CDOTAGamerulesProxy|CDOTA_PlayerResource|CDOTA_DataDire|CDOTA_DataRadiant";

    private static final Predicate<DTClass> ENTITY_FILTER = dt -> {
        String n = dt.getDtName();
        return switch (n) {
            case "CDOTAGamerulesProxy",
                 "CDOTA_PlayerResource",
                 "CDOTA_DataDire",
                 "CDOTA_DataRadiant" -> true;
            default -> n.startsWith("CDOTA_Unit_Hero_")
                    || n.startsWith("CDOTA_BaseNPC_Tower")
                    || n.startsWith("CDOTA_NPC_Observer_Ward");
        };
    };

    private static final String[] TACTICAL_MODIFIER_KEYWORDS = new String[]{
            "stun", "root", "silence", "hex", "sheep", "fear", "taunt", "banish", "sleep",
            "terrorize", "cursed_crown", "bramble", "bedlam", "shadow_realm",
            "soulbind", "ink_swell", "dark_portrait", "phantom",
            "shackle", "windrun", "focusfire",
            "bushwhack", "sharpshooter", "scurry",
            "ravage", "reverse_polarity", "skewer", "burrowstrike", "epicenter",
            "winters_curse", "cold_embrace", "guardian_angel", "repel", "heavenly_grace",
            "black_king_bar", "bkb", "ghost", "ethereal", "glimmer", "smoke_of_deceit",
            "eul", "cyclone", "wind_waker", "force_staff", "hurricane_pike",
            "lotus_orb", "aeon_disk", "solar_crest", "pavise",
            "essence_distiller", "spirit_vessel", "urn", "teleporting"
    };

    private Entity gameRulesProxy;
    private Entity playerResource;
    private Entity dataRadiant;
    private Entity dataDire;
    private int serverTick = 0;
    private int rawTime = 0;
    private float rawTimeFl = 0.0f;
    private int gameStartTime = 0;
    private float gameStartTimeFl = 0.0f;
    private int lastRecordedClockSec = Integer.MIN_VALUE;
    private int lastRecordedQuarter = Integer.MIN_VALUE;
    private boolean init = false;
    private boolean postGame = false;
    private final int[] validIndices = new int[10];
    private final Map<String, Integer> heroNameToSlot = new HashMap<>();
    private final Map<Integer, float[]> latestPosBySlot = new HashMap<>();
    private final Map<Integer, int[]> latestVitalsBySlot = new HashMap<>(); // [hp, maxHp, mana, maxMana, level]

    // Output structures
    private final Set<Entity> towerEntities = new LinkedHashSet<>();
    private final Map<Integer, Map<String, Object>> towerMetaByHandle = new LinkedHashMap<>();
    private final Map<Integer, Map<String, Object>> activeWardsByHandle = new LinkedHashMap<>();
    private final List<Map<String, Object>> demWards = new ArrayList<>();
    private final List<int[]> recentWardItemCasts = new ArrayList<>(); // [clockSec, slot, isSentry01]
    private final Map<String, List<int[]>> demMinuteStats = new LinkedHashMap<>();
    private final List<Map<String, Object>> demPurchases = new ArrayList<>();
    private final List<Map<String, Object>> demObjectives = new ArrayList<>();
    private final Map<String, List<Map<String, Object>>> tickPositions = new LinkedHashMap<>();
    private final Map<String, List<int[]>> combatSubTicks = new LinkedHashMap<>();
    private final List<Map<String, Object>> demTowers = new ArrayList<>();
    private boolean towersCaptured = false;
    private final List<Map<String, Object>> demLaneEvents = new ArrayList<>();
    private final List<Map<String, Object>> demCombatEvents = new ArrayList<>();
    private final Map<String, Map<String, Object>> damageBurstBuckets = new LinkedHashMap<>();
    private final Set<String> dedupEventKeys = new HashSet<>();

    @OnEntityCreated(classPattern = SINGLETON_CLASSES)
    public void onSingletonCreated(Context ctx, Entity e) {
        String n = e.getDtClass().getDtName();
        if ("CDOTAGamerulesProxy".equals(n)) gameRulesProxy = e;
        else if ("CDOTA_PlayerResource".equals(n)) playerResource = e;
        else if ("CDOTA_DataRadiant".equals(n)) dataRadiant = e;
        else if ("CDOTA_DataDire".equals(n)) dataDire = e;
    }

    @OnEntityDeleted(classPattern = SINGLETON_CLASSES)
    public void onSingletonDeleted(Context ctx, Entity e) {
        if (gameRulesProxy == e) gameRulesProxy = null;
        if (playerResource == e) playerResource = null;
        if (dataRadiant == e) dataRadiant = null;
        if (dataDire == e) dataDire = null;
    }

    @OnEntityCreated(classPattern = "CDOTA_BaseNPC_Tower.*")
    public void onTowerCreated(Context ctx, Entity e) {
        towerEntities.add(e);
    }

    @OnEntityDeleted(classPattern = "CDOTA_BaseNPC_Tower.*")
    public void onTowerDeleted(Context ctx, Entity e) {
        towerEntities.remove(e);
        if (!postGame && gameStartTime > 0) {
            Map<String, Object> tm = towerMetaByHandle.get(e.getHandle());
            if (tm != null && !tm.containsKey("destroyed_sec")) {
                tm.put("destroyed_sec", Math.max(0, lastRecordedClockSec));
            }
        }
    }

    @OnEntityCreated(classPattern = "CDOTA_NPC_Observer_Ward.*")
    public void onWardCreated(Context ctx, Entity e) {
        if (postGame || gameStartTime == 0) return;
        boolean isSentry = e.getDtClass().getDtName().contains("TrueSight");
        Integer team = prop(e, "m_iTeamNum", null);
        Integer cx = prop(e, "CBodyComponent.m_cellX", null);
        Integer cy = prop(e, "CBodyComponent.m_cellY", null);
        Float vx = prop(e, "CBodyComponent.m_vecX", null);
        Float vy = prop(e, "CBodyComponent.m_vecY", null);
        Float x = preciseCoord(cx, vx);
        Float y = preciseCoord(cy, vy);
        int cSec = lastRecordedClockSec > -90 ? lastRecordedClockSec : 0;

        // Match owner slot via recent ward item activation on same team, fallback to closest hero on team
        int ownerSlot = -1;
        for (int i = recentWardItemCasts.size() - 1; i >= 0; i--) {
            int[] rc = recentWardItemCasts.get(i);
            if (Math.abs(cSec - rc[0]) <= 3) {
                boolean slotRad = rc[1] < 5;
                if (team == null || (team == 2 && slotRad) || (team == 3 && !slotRad)) {
                    ownerSlot = rc[1];
                    break;
                }
            }
        }
        if (ownerSlot < 0 && x != null && y != null && team != null) {
            float bestD = 9999f;
            int s0 = (team == 2) ? 0 : 5;
            for (int sl = s0; sl < s0 + 5; sl++) {
                float[] hp = latestPosBySlot.get(sl);
                if (hp != null) {
                    float d = (float) Math.hypot(hp[0] - x, hp[1] - y);
                    if (d < bestD) { bestD = d; ownerSlot = sl; }
                }
            }
        }

        Map<String, Object> wm = new LinkedHashMap<>();
        wm.put("ward_type", isSentry ? "sentry" : "observer");
        wm.put("team", team != null ? team : 0);
        wm.put("slot", ownerSlot);
        wm.put("placed_sec", cSec);
        if (x != null) wm.put("x", x);
        if (y != null) wm.put("y", y);
        activeWardsByHandle.put(e.getHandle(), wm);
        demWards.add(wm);
    }

    @OnEntityDeleted(classPattern = "CDOTA_NPC_Observer_Ward.*")
    public void onWardDeleted(Context ctx, Entity e) {
        Map<String, Object> wm = activeWardsByHandle.remove(e.getHandle());
        if (wm != null && !postGame && lastRecordedClockSec > -80) {
            wm.put("left_sec", lastRecordedClockSec);
        }
    }

    @OnMessage(CNETMsg_Tick.class)
    public void onTickMsg(CNETMsg_Tick msg) {
        serverTick = msg.getTick();
    }

    @SuppressWarnings("unchecked")
    private <T> T prop(Entity e, String name, Integer idx) {
        try {
            if (e == null) return null;
            if (idx != null) {
                name = name.replace("%i", String.format("%04d", idx));
            }
            FieldPath fp = e.getFieldPathForName(name);
            if (fp == null) return null;
            return (T) e.getPropertyForFieldPath(fp);
        } catch (Exception ex) {
            return null;
        }
    }

    private Float preciseCoord(Integer cell, Float vec) {
        if (cell == null || vec == null || !Float.isFinite(vec)) return null;
        return Math.round(((cell * 128.0f + vec) / 128.0f) * 100.0f) / 100.0f;
    }

    private String[] combatLogNames(String dtName) {
        String ending = dtName.substring("CDOTA_Unit_Hero_".length());
        return new String[]{
                "npc_dota_hero_" + ending.toLowerCase(),
                "npc_dota_hero" + ending.replaceAll("([A-Z])", "_$1").toLowerCase()
        };
    }

    private boolean isTacticalModifier(String inflictor) {
        if (inflictor == null) return false;
        String low = inflictor.toLowerCase();
        for (String kw : TACTICAL_MODIFIER_KEYWORDS) {
            if (low.contains(kw)) return true;
        }
        return false;
    }

    @UsesStringTable("EntityNames")
    @UsesEntities
    @OnTickStart
    public void onTickStart(Context ctx, boolean synthetic) {
        if (gameRulesProxy == null || playerResource == null) return;

        Float oldTime = prop(gameRulesProxy, "m_pGameRules.m_fGameTime", null);
        if (oldTime == null) {
            Boolean paused = prop(gameRulesProxy, "m_pGameRules.m_bGamePaused", null);
            boolean isPaused = paused != null && paused;
            Integer pStart = prop(gameRulesProxy, "m_pGameRules.m_nPauseStartTick", null);
            Integer pTotal = prop(gameRulesProxy, "m_pGameRules.m_nTotalPausedTicks", null);
            int tTick = (isPaused && pStart != null) ? pStart : serverTick;
            int pTicks = pTotal != null ? pTotal : 0;
            rawTimeFl = (float) (tTick - pTicks) / 30.0f;
            rawTime = Math.round(rawTimeFl);
        } else {
            rawTimeFl = oldTime;
            rawTime = Math.round(oldTime);
        }

        Float startFl = prop(gameRulesProxy, "m_pGameRules.m_flGameStartTime", null);
        if (gameStartTime == 0 && startFl != null && startFl > 0.0f) {
            gameStartTimeFl = startFl;
            gameStartTime = Math.round(startFl);
        }

        if (!init) {
            int added = 0;
            int i = 0;
            boolean waiting = false;
            while (added < 10 && i < 30) {
                Integer pTeam = prop(playerResource, "m_vecPlayerData.%i.m_iPlayerTeam", i);
                if (pTeam != null && (pTeam == 2 || pTeam == 3)) {
                    validIndices[added] = i;
                    added++;
                } else if (pTeam != null && pTeam == 14) {
                    waiting = true;
                }
                i++;
            }
            if (added == 10 && !waiting) {
                init = true;
            }
        }

        if (!init || postGame || gameStartTime == 0) return;

        // Unified monotonic 4Hz clock axis: eliminates 0.5s Math.round phase-shift jitter between 1s and 0.25s frames
        float clockFl = rawTimeFl - gameStartTimeFl;
        int quarterIdx = (int) Math.floor(clockFl * 4.0f);
        if (quarterIdx < -300 || quarterIdx <= lastRecordedQuarter) return;
        lastRecordedQuarter = quarterIdx;

        int clockSec = Math.floorDiv(quarterIdx, 4);
        boolean isExactSecond = (quarterIdx % 4 == 0);
        boolean recordFullSecond = isExactSecond && (clockSec >= -75 && clockSec > lastRecordedClockSec);
        if (recordFullSecond) {
            lastRecordedClockSec = clockSec;
        }

        Entities entities = ctx.getProcessor(Entities.class);
        if (!towersCaptured && clockSec >= 1) {
            captureInitialTowers(ctx, entities);
        }
        if (recordFullSecond && towersCaptured) {
            for (Entity te : towerEntities) {
                Map<String, Object> tm = towerMetaByHandle.get(te.getHandle());
                if (tm != null && !tm.containsKey("destroyed_sec")) {
                    Integer ls = prop(te, "m_lifeState", null);
                    Integer hp = prop(te, "m_iHealth", null);
                    if ((ls != null && ls != 0) || (hp != null && hp <= 0)) {
                        tm.put("destroyed_sec", clockSec);
                    }
                }
            }
            // Refresh coordinates for newly spawned wards that lacked x/y on creation tick
            for (Map.Entry<Integer, Map<String, Object>> we : activeWardsByHandle.entrySet()) {
                Map<String, Object> wm = we.getValue();
                if (!wm.containsKey("x")) {
                    Entity wEnt = entities.getByHandle(we.getKey());
                    if (wEnt != null) {
                        Float wx = preciseCoord(prop(wEnt, "CBodyComponent.m_cellX", null), prop(wEnt, "CBodyComponent.m_vecX", null));
                        Float wy = preciseCoord(prop(wEnt, "CBodyComponent.m_cellY", null), prop(wEnt, "CBodyComponent.m_vecY", null));
                        if (wx != null && wy != null) { wm.put("x", wx); wm.put("y", wy); }
                    }
                }
            }
        }
        if (recordFullSecond && clockSec >= 0 && clockSec % 60 == 0) {
            captureMinuteEconomySnapshot(clockSec / 60);
        }

        List<Map<String, Object>> snaps = recordFullSecond ? new ArrayList<>(10) : null;
        List<int[]> subSnaps = (!recordFullSecond && !isExactSecond) ? new ArrayList<>(10) : null;
        for (int slot = 0; slot < 10; slot++) {
            int vIdx = validIndices[slot];
            Integer heroId = prop(playerResource, "m_vecPlayerTeamData.%i.m_nSelectedHeroID", vIdx);
            Integer handle = prop(playerResource, "m_vecPlayerTeamData.%i.m_hSelectedHero", vIdx);
            Integer level = prop(playerResource, "m_vecPlayerTeamData.%i.m_iLevel", vIdx);
            if (handle == null) continue;
            Entity he = entities.getByHandle(handle);
            if (he == null) continue;

            Integer cx = prop(he, "CBodyComponent.m_cellX", null);
            Integer cy = prop(he, "CBodyComponent.m_cellY", null);
            Float vx = prop(he, "CBodyComponent.m_vecX", null);
            Float vy = prop(he, "CBodyComponent.m_vecY", null);
            Float x = preciseCoord(cx, vx);
            Float y = preciseCoord(cy, vy);
            if (x == null || y == null) continue;

            Integer hp = prop(he, "m_iHealth", null);
            Integer maxHp = prop(he, "m_iMaxHealth", null);
            Float mana = prop(he, "m_flMana", null);
            Float maxMana = prop(he, "m_flMaxMana", null);
            Integer lifeState = prop(he, "m_lifeState", null);

            if (heroId != null && heroId > 0) {
                for (String cname : combatLogNames(he.getDtClass().getDtName())) {
                    heroNameToSlot.put(cname, slot);
                }
            }
            int hpVal = hp != null ? hp : 0;
            int maxHpVal = maxHp != null ? Math.max(1, maxHp) : 1;
            int manaVal = mana != null ? Math.round(mana) : 0;
            int maxManaVal = maxMana != null ? Math.max(1, Math.round(maxMana)) : 1;
            int lvlVal = level != null ? level : 1;
            boolean isAlive = (lifeState == null || lifeState == 0);

            latestPosBySlot.put(slot, new float[]{x, y});
            latestVitalsBySlot.put(slot, new int[]{hpVal, maxHpVal, manaVal, maxManaVal, lvlVal});

            if (snaps != null) {
                Map<String, Object> m = new LinkedHashMap<>();
                m.put("slot", slot);
                m.put("hero_id", heroId != null ? heroId : 0);
                m.put("x", x);
                m.put("y", y);
                m.put("hp", hpVal);
                m.put("max_hp", maxHpVal);
                m.put("mana", manaVal);
                m.put("max_mana", maxManaVal);
                m.put("alive", isAlive);
                m.put("level", lvlVal);
                snaps.add(m);
            } else if (subSnaps != null) {
                int hpPct = isAlive ? Math.max(1, Math.min(100, Math.round(hpVal * 100.0f / maxHpVal))) : 0;
                // Store x*100, y*100 (0.01 grid cell = ~1.28 Dota units precision!)
                subSnaps.add(new int[]{slot, Math.round(x * 100.0f), Math.round(y * 100.0f), hpPct, isAlive ? 1 : 0});
            }
        }
        if (snaps != null && !snaps.isEmpty()) {
            tickPositions.put(String.valueOf(clockSec), snaps);
        } else if (subSnaps != null && !subSnaps.isEmpty() && hasEnemyProximity24Cells(subSnaps)) {
            combatSubTicks.put(String.valueOf(quarterIdx), subSnaps);
        }
    }

    private void captureInitialTowers(Context ctx, Entities entities) {
        try {
            skadistats.clarity.processor.stringtables.StringTables stProc =
                    ctx.getProcessor(skadistats.clarity.processor.stringtables.StringTables.class);
            skadistats.clarity.model.StringTable entityNames =
                    stProc != null ? stProc.forName("EntityNames") : null;

            List<Map<String, Object>> found = new ArrayList<>();
            for (Entity te : towerEntities) {
                Integer team = prop(te, "m_iTeamNum", null);
                if (team == null || (team != 2 && team != 3)) continue;
                Integer cx = prop(te, "CBodyComponent.m_cellX", null);
                Integer cy = prop(te, "CBodyComponent.m_cellY", null);
                Float vx = prop(te, "CBodyComponent.m_vecX", null);
                Float vy = prop(te, "CBodyComponent.m_vecY", null);
                Float x = preciseCoord(cx, vx);
                Float y = preciseCoord(cy, vy);
                if (x == null || y == null) continue;

                String eName = "";
                Integer nameIdx = prop(te, "m_pEntity.m_nameStringableIndex", null);
                if (entityNames != null && nameIdx != null && nameIdx >= 0) {
                    try {
                        String rawN = entityNames.getNameByIndex(nameIdx);
                        if (rawN != null) eName = rawN;
                    } catch (Exception ignored) {
                    }
                }
                Map<String, Object> tm = new LinkedHashMap<>();
                tm.put("team", team); // 2 = Radiant, 3 = Dire
                tm.put("key", eName);
                tm.put("x", x);
                tm.put("y", y);
                found.add(tm);
                towerMetaByHandle.put(te.getHandle(), tm);
            }
            if (found.size() >= 18) {
                demTowers.clear();
                demTowers.addAll(found);
                towersCaptured = true;
            }
        } catch (Exception ignored) {
        }
    }

    private void captureMinuteEconomySnapshot(int minuteIdx) {
        if (dataRadiant == null && dataDire == null) return;
        List<int[]> rows = new ArrayList<>(10);
        for (int slot = 0; slot < 10; slot++) {
            Entity td = (slot < 5) ? dataRadiant : dataDire;
            if (td == null) continue;
            int tIdx = slot % 5;
            Integer nw = prop(td, "m_vecDataTeam.%i.m_iNetWorth", tIdx);
            Integer eg = prop(td, "m_vecDataTeam.%i.m_iTotalEarnedGold", tIdx);
            Integer xp = prop(td, "m_vecDataTeam.%i.m_iTotalEarnedXP", tIdx);
            Integer lh = prop(td, "m_vecDataTeam.%i.m_iLastHitCount", tIdx);
            Integer dn = prop(td, "m_vecDataTeam.%i.m_iDenyCount", tIdx);
            Integer st = prop(td, "m_vecDataTeam.%i.m_iCampsStacked", tIdx);
            int goldVal = (eg != null && eg > 0) ? eg : (nw != null ? nw : 0);
            int nwVal = nw != null ? nw : goldVal;
            rows.add(new int[]{
                    slot,
                    goldVal,
                    nwVal,
                    xp != null ? xp : 0,
                    lh != null ? lh : 0,
                    dn != null ? dn : 0,
                    st != null ? st : 0
            });
        }
        if (!rows.isEmpty()) {
            demMinuteStats.put(String.valueOf(minuteIdx), rows);
        }
    }

    private boolean hasEnemyProximity24Cells(List<int[]> subSnaps) {
        // Check if any alive Radiant hero (slot < 5) is within 24.0 grid cells (~3072 units) of any alive Dire hero (slot >= 5)
        for (int i = 0; i < subSnaps.size(); i++) {
            int[] a = subSnaps.get(i);
            if (a[0] >= 5 || a[4] == 0) continue;
            for (int j = 0; j < subSnaps.size(); j++) {
                int[] b = subSnaps.get(j);
                if (b[0] < 5 || b[4] == 0) continue;
                long dx100 = a[1] - b[1];
                long dy100 = a[2] - b[2];
                if (dx100 * dx100 + dy100 * dy100 <= 5760000L) {
                    return true;
                }
            }
        }
        return false;
    }

    private void attachActorPosAndVitals(Map<String, Object> ev, Integer slot) {
        if (slot == null) return;
        ev.put("slot", slot);
        float[] pos = latestPosBySlot.get(slot);
        if (pos != null) {
            ev.put("x", pos[0]);
            ev.put("y", pos[1]);
        }
        int[] vit = latestVitalsBySlot.get(slot);
        if (vit != null) {
            ev.put("hp", vit[0]);
            ev.put("max_hp", vit[1]);
            ev.put("mana", vit[2]);
        }
    }

    @OnCombatLogEntry
    public void onCombatLog(Context ctx, CombatLogEntry cle) {
        try {
            DOTA_COMBATLOG_TYPES ctype = cle.getType();
            if (ctype == DOTA_COMBATLOG_TYPES.DOTA_COMBATLOG_GAME_STATE) {
                if (cle.getValue() == 5 && gameStartTime == 0) {
                    gameStartTimeFl = cle.getTimestamp();
                    gameStartTime = Math.round(gameStartTimeFl);
                } else if (cle.getValue() == 6) {
                    postGame = true;
                }
                return;
            }
            if (gameStartTime == 0 || postGame) return;
            float exactSec = cle.getTimestamp() - (gameStartTimeFl > 0.0f ? gameStartTimeFl : (float) gameStartTime);
            int clockSec = Math.round(exactSec);
            int timeMs = Math.round(exactSec * 1000.0f);
            if (clockSec < -75) return;

            String atk = cle.getAttackerName();
            String tgt = cle.getTargetName();
            String inf = cle.getInflictorName();

            // A. Full-match Hero Ability Casts
            if (ctype == DOTA_COMBATLOG_TYPES.DOTA_COMBATLOG_ABILITY) {
                if (atk != null && atk.startsWith("npc_dota_hero_") && !cle.isAttackerIllusion() && inf != null) {
                    Integer slot = heroNameToSlot.get(atk);
                    Map<String, Object> ev = new LinkedHashMap<>();
                    ev.put("time_sec", clockSec);
                    ev.put("time_ms", timeMs);
                    ev.put("kind", "ability");
                    attachActorPosAndVitals(ev, slot);
                    ev.put("attacker", atk);
                    ev.put("ability", inf);
                    if (tgt != null && !tgt.equals("dota_unknown")) {
                        ev.put("target", tgt);
                        ev.put("target_illusion", cle.isTargetIllusion());
                        Integer tSlot = heroNameToSlot.get(tgt);
                        if (tSlot != null) ev.put("target_slot", tSlot);
                    }
                    demCombatEvents.add(ev);
                }
                return;
            }

            // B. Full-match Hero Item Activations
            if (ctype == DOTA_COMBATLOG_TYPES.DOTA_COMBATLOG_ITEM) {
                if (atk != null && atk.startsWith("npc_dota_hero_") && !cle.isAttackerIllusion() && inf != null) {
                    Integer slot = heroNameToSlot.get(atk);
                    if (slot != null && (inf.contains("ward_observer") || inf.contains("ward_sentry") || inf.contains("ward_dispenser"))) {
                        recentWardItemCasts.add(new int[]{clockSec, slot, inf.contains("sentry") ? 1 : 0});
                    }
                    Map<String, Object> ev = new LinkedHashMap<>();
                    ev.put("time_sec", clockSec);
                    ev.put("time_ms", timeMs);
                    ev.put("kind", "item");
                    attachActorPosAndVitals(ev, slot);
                    ev.put("attacker", atk);
                    ev.put("item", inf);
                    if (tgt != null && !tgt.equals("dota_unknown")) {
                        ev.put("target", tgt);
                        ev.put("target_illusion", cle.isTargetIllusion());
                        Integer tSlot = heroNameToSlot.get(tgt);
                        if (tSlot != null) ev.put("target_slot", tSlot);
                    }
                    demCombatEvents.add(ev);
                }
                return;
            }

            // B2. Item Purchases (for full L3 backfill when OpenDota didn't parse the match)
            if (ctype == DOTA_COMBATLOG_TYPES.DOTA_COMBATLOG_PURCHASE) {
                String valName = cle.getValueName();
                if (tgt != null && tgt.startsWith("npc_dota_hero_") && valName != null) {
                    Integer bSlot = heroNameToSlot.get(tgt);
                    if (bSlot != null) {
                        Map<String, Object> pev = new LinkedHashMap<>();
                        pev.put("time_sec", clockSec);
                        pev.put("slot", bSlot);
                        pev.put("key", valName.startsWith("item_") ? valName.substring(5) : valName);
                        demPurchases.add(pev);
                    }
                }
                return;
            }

            // C. Key Tactical Modifiers (Stuns / Saves / BKB / Smoke Apply & Smoke Break)
            if (ctype == DOTA_COMBATLOG_TYPES.DOTA_COMBATLOG_MODIFIER_ADD) {
                if (tgt != null && tgt.startsWith("npc_dota_hero_") && !cle.isTargetIllusion() && isTacticalModifier(inf)) {
                    Integer tSlot = heroNameToSlot.get(tgt);
                    String dedup = "mod_add_" + clockSec + "_" + tgt + "_" + inf;
                    if (dedupEventKeys.add(dedup)) {
                        Map<String, Object> ev = new LinkedHashMap<>();
                        ev.put("time_sec", clockSec);
                        ev.put("time_ms", timeMs);
                        ev.put("kind", "modifier_add");
                        attachActorPosAndVitals(ev, tSlot);
                        if (atk != null) {
                            ev.put("attacker", atk);
                            Integer aSlot = heroNameToSlot.get(atk);
                            if (aSlot != null) ev.put("attacker_slot", aSlot);
                        }
                        ev.put("target", tgt);
                        ev.put("modifier", inf);
                        demCombatEvents.add(ev);
                    }
                }
                return;
            }

            if (ctype == DOTA_COMBATLOG_TYPES.DOTA_COMBATLOG_MODIFIER_REMOVE) {
                if (tgt != null && tgt.startsWith("npc_dota_hero_") && !cle.isTargetIllusion()
                        && inf != null && inf.contains("smoke_of_deceit")) {
                    Integer tSlot = heroNameToSlot.get(tgt);
                    String dedup = "smoke_brk_" + (clockSec / 2) + "_" + tgt;
                    if (dedupEventKeys.add(dedup)) {
                        Map<String, Object> ev = new LinkedHashMap<>();
                        ev.put("time_sec", clockSec);
                        ev.put("time_ms", timeMs);
                        ev.put("kind", "smoke_break");
                        attachActorPosAndVitals(ev, tSlot);
                        ev.put("target", tgt);
                        demCombatEvents.add(ev);
                    }
                }
                return;
            }

            // D. Real Hero Kills + Roshan/Tormentor/Ward/Building Kills
            if (ctype == DOTA_COMBATLOG_TYPES.DOTA_COMBATLOG_DEATH) {
                if (tgt != null && tgt.contains("roshan")) {
                    Map<String, Object> rosh = new LinkedHashMap<>();
                    rosh.put("time", clockSec);
                    rosh.put("type", "CHAT_MESSAGE_ROSHAN_KILL");
                    demObjectives.add(rosh);
                    return;
                }
                if (tgt != null && (tgt.contains("miniboss") || tgt.contains("tormentor"))) {
                    Map<String, Object> mb = new LinkedHashMap<>();
                    mb.put("time", clockSec);
                    mb.put("type", "CHAT_MESSAGE_MINIBOSS_KILL");
                    demObjectives.add(mb);
                    return;
                }
                if (tgt != null && tgt.contains("observer_ward") && atk != null && atk.startsWith("npc_dota_hero_")) {
                    // Tag deward killer on closest recently active observer ward
                    for (int i = demWards.size() - 1; i >= 0; i--) {
                        Map<String, Object> wm = demWards.get(i);
                        Integer ls = (Integer) wm.get("left_sec");
                        if ("observer".equals(wm.get("ward_type")) && !wm.containsKey("killer")
                                && (ls == null || Math.abs(ls - clockSec) <= 3)) {
                            wm.put("killer", atk);
                            wm.put("left_sec", clockSec);
                            break;
                        }
                    }
                    return;
                }
                if (tgt != null && tgt.startsWith("npc_dota_hero_") && !cle.isTargetIllusion()) {
                    Integer tSlot = heroNameToSlot.get(tgt);
                    Map<String, Object> ev = new LinkedHashMap<>();
                    ev.put("time_sec", clockSec);
                    ev.put("time_ms", timeMs);
                    ev.put("kind", "kill");
                    attachActorPosAndVitals(ev, tSlot);
                    ev.put("attacker", atk != null ? atk : "");
                    Integer aSlot = atk != null ? heroNameToSlot.get(atk) : null;
                    if (aSlot != null) ev.put("attacker_slot", aSlot);
                    ev.put("target", tgt);
                    if (tSlot != null) ev.put("target_slot", tSlot);
                    if (inf != null) ev.put("inflictor", inf);
                    demCombatEvents.add(ev);
                }
                return;
            }

            // E. Damage Events (Hero-vs-Hero 3s micro-bursts across full match + Early Lane Mechanics <= 15m)
            if (ctype != DOTA_COMBATLOG_TYPES.DOTA_COMBATLOG_DAMAGE) return;
            if (atk == null || tgt == null) return;

            // E1. Hero-vs-Hero Damage (per-hit basic attack projectiles + 3-second micro-bursts across full match)
            if (atk.startsWith("npc_dota_hero_") && tgt.startsWith("npc_dota_hero_") && !cle.isTargetIllusion()) {
                int dmg = cle.getValue();
                if (dmg > 0) {
                    String srcName = (inf != null && !inf.isEmpty()) ? inf : "attack";
                    Integer aSlot = heroNameToSlot.get(atk);
                    Integer tSlot = heroNameToSlot.get(tgt);

                    // Emit individual hero basic auto-attack projectile events (throttled at 180ms per pair)
                    if (!cle.isAttackerIllusion() && ("attack".equals(srcName) || "dota_unknown".equals(srcName))
                            && aSlot != null && tSlot != null) {
                        String atkDedup = "aa_" + aSlot + "_" + tSlot + "_" + (timeMs / 180);
                        if (dedupEventKeys.add(atkDedup)) {
                            Map<String, Object> aaEv = new LinkedHashMap<>();
                            aaEv.put("time_sec", clockSec);
                            aaEv.put("time_ms", timeMs);
                            aaEv.put("kind", "attack");
                            aaEv.put("slot", aSlot);
                            aaEv.put("target_slot", tSlot);
                            aaEv.put("value", dmg);
                            demCombatEvents.add(aaEv);
                        }
                    }

                    int bucket3s = Math.max(-25, clockSec / 3);
                    String bKey = bucket3s + "|" + atk + "|" + tgt + "|" + srcName;
                    Map<String, Object> existing = damageBurstBuckets.get(bKey);
                    if (existing == null) {
                        Map<String, Object> ev = new LinkedHashMap<>();
                        ev.put("time_sec", clockSec);
                        ev.put("time_ms", timeMs);
                        ev.put("kind", "damage");
                        if (aSlot != null) ev.put("slot", aSlot);
                        if (tSlot != null) ev.put("target_slot", tSlot);
                        ev.put("attacker", atk);
                        ev.put("target", tgt);
                        ev.put("inflictor", srcName);
                        ev.put("value", dmg);
                        ev.put("hits", 1);
                        damageBurstBuckets.put(bKey, ev);
                        demCombatEvents.add(ev);
                    } else {
                        existing.put("value", ((Integer) existing.get("value")) + dmg);
                        existing.put("hits", ((Integer) existing.get("hits")) + 1);
                    }
                }
            }

            if (clockSec < 0 || clockSec > 900) return;

            // E2. Neutral camp pull detection: neutral creep fights lane creep in first 10 min
            boolean neutralVsLane = (atk.startsWith("npc_dota_neutral_") && tgt.startsWith("npc_dota_creep_"))
                    || (tgt.startsWith("npc_dota_neutral_") && atk.startsWith("npc_dota_creep_"));
            if (neutralVsLane && clockSec <= 630) {
                String creepSide = (atk.contains("goodguys") || tgt.contains("goodguys")) ? "radiant_wave" : "dire_wave";
                int bucket = clockSec / 25;
                String dkey = "pull_" + creepSide + "_" + bucket;
                if (dedupEventKeys.add(dkey)) {
                    Map<String, Object> ev = new LinkedHashMap<>();
                    ev.put("time_sec", clockSec);
                    ev.put("event_type", "neutral_pull");
                    ev.put("wave_side", creepSide);
                    ev.put("detail", atk + " <-> " + tgt);
                    demLaneEvents.add(ev);
                }
            }

            // E3. Stack timing hit detection (:51 ~ :56)
            if (heroNameToSlot.containsKey(atk) && tgt.startsWith("npc_dota_neutral_")) {
                int secInMin = ((clockSec % 60) + 60) % 60;
                if (secInMin >= 51 && secInMin <= 56) {
                    int slot = heroNameToSlot.get(atk);
                    String dkey = "stack_" + slot + "_" + (clockSec / 60);
                    if (dedupEventKeys.add(dkey)) {
                        float[] pos = latestPosBySlot.getOrDefault(slot, new float[]{0f, 0f});
                        Map<String, Object> ev = new LinkedHashMap<>();
                        ev.put("time_sec", clockSec);
                        ev.put("slot", slot);
                        ev.put("event_type", "stack_pull_hit");
                        ev.put("x", pos[0]);
                        ev.put("y", pos[1]);
                        ev.put("detail", tgt);
                        demLaneEvents.add(ev);
                    }
                }
            }

            // E4. Wave cutting / creep dragging behind enemy T1 tower (0:30 ~ 9:00)
            if (clockSec >= 30 && clockSec <= 540 && heroNameToSlot.containsKey(atk) && tgt.startsWith("npc_dota_creep_")) {
                int slot = heroNameToSlot.get(atk);
                boolean isRadHero = slot < 5;
                boolean isEnemyCreep = (isRadHero && tgt.contains("badguys")) || (!isRadHero && tgt.contains("goodguys"));
                if (isEnemyCreep) {
                    float[] pos = latestPosBySlot.get(slot);
                    if (pos != null) {
                        boolean deepBehindEnemyT1 = isRadHero
                                ? ((pos[0] < 96 && pos[1] > 158) || (pos[0] > 164 && pos[1] > 125))
                                : ((pos[0] > 158 && pos[1] < 96) || (pos[0] < 92 && pos[1] < 130));
                        if (deepBehindEnemyT1) {
                            String dkey = "drag_" + slot + "_" + (clockSec / 30);
                            if (dedupEventKeys.add(dkey)) {
                                Map<String, Object> ev = new LinkedHashMap<>();
                                ev.put("time_sec", clockSec);
                                ev.put("slot", slot);
                                ev.put("event_type", "wave_cut_or_drag");
                                ev.put("x", pos[0]);
                                ev.put("y", pos[1]);
                                ev.put("detail", "断兵/勾兵坐标 [" + pos[0] + ", " + pos[1] + "]");
                                demLaneEvents.add(ev);
                            }
                        }
                    }
                }
            }
        } catch (Exception ignored) {
        }
    }

    private static String ensureDecompressedDem(String inFile) throws Exception {
        Path p = Path.of(inFile);
        byte[] head = new byte[4];
        try (InputStream is = new FileInputStream(p.toFile())) {
            int n = is.read(head);
            if (n < 4) return inFile;
        }
        if ((head[0] & 0xFF) == 0x28 && (head[1] & 0xFF) == 0xB5 && (head[2] & 0xFF) == 0x2F && (head[3] & 0xFF) == 0xFD) {
            Path tempDem = Path.of(inFile + ".unpacked.dem");
            try (InputStream fis = new BufferedInputStream(new FileInputStream(p.toFile()), 262144);
                 ZstdInputStream zis = new ZstdInputStream(fis);
                 FileOutputStream fos = new FileOutputStream(tempDem.toFile())) {
                zis.transferTo(fos);
            }
            Files.move(tempDem, p, java.nio.file.StandardCopyOption.REPLACE_EXISTING);
        }
        return inFile;
    }

    public static void main(String[] args) throws Exception {
        if (args.length < 2) {
            System.err.println("Usage: java -jar clarity-trace-extractor.jar <input.dem> <output.trace.json>");
            System.exit(2);
        }
        String inFile = ensureDecompressedDem(args[0]);
        String outFile = args[1];

        TraceMain processor = new TraceMain();
        SimpleRunner runner = new SimpleRunner(new MappedFileSource(inFile));
        runner.withEntityFilter(ENTITY_FILTER);
        runner.runWith(processor);

        processor.demCombatEvents.sort(Comparator.comparingInt(e -> (Integer) e.getOrDefault("time_sec", 0)));

        // Capture final minute snapshot at end of match
        if (processor.lastRecordedClockSec > 0) {
            processor.captureMinuteEconomySnapshot((processor.lastRecordedClockSec + 30) / 60);
        }

        Map<String, Object> root = new LinkedHashMap<>();
        root.put("schema_version", SCHEMA_VERSION);
        root.put("game_start_time", processor.gameStartTime);
        root.put("tick_count", processor.tickPositions.size());
        root.put("sub_tick_count", processor.combatSubTicks.size());
        root.put("tick_positions", processor.tickPositions);
        root.put("combat_sub_ticks", processor.combatSubTicks);
        root.put("dem_towers", processor.demTowers);
        root.put("dem_wards", processor.demWards);
        root.put("dem_minute_stats", processor.demMinuteStats);
        root.put("dem_purchases", processor.demPurchases);
        root.put("dem_objectives", processor.demObjectives);
        root.put("dem_lane_events", processor.demLaneEvents);
        root.put("dem_combat_events", processor.demCombatEvents);

        try (FileWriter fw = new FileWriter(outFile, StandardCharsets.UTF_8)) {
            new Gson().toJson(root, fw);
        }
    }
}
