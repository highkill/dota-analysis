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

    private static final String SINGLETON_CLASSES =
            "CDOTAGamerulesProxy|CDOTA_PlayerResource|CDOTA_DataDire|CDOTA_DataRadiant";

    private static final Predicate<DTClass> ENTITY_FILTER = dt -> {
        String n = dt.getDtName();
        return switch (n) {
            case "CDOTAGamerulesProxy",
                 "CDOTA_PlayerResource",
                 "CDOTA_DataDire",
                 "CDOTA_DataRadiant" -> true;
            default -> n.startsWith("CDOTA_Unit_Hero_");
        };
    };

    private Entity gameRulesProxy;
    private Entity playerResource;
    private int serverTick = 0;
    private int rawTime = 0;
    private int gameStartTime = 0;
    private int lastRecordedClockSec = Integer.MIN_VALUE;
    private boolean init = false;
    private boolean postGame = false;
    private final int[] validIndices = new int[10];
    private final Map<String, Integer> heroNameToSlot = new HashMap<>();
    private final Map<Integer, float[]> latestPosBySlot = new HashMap<>();

    // Output structures
    private final Map<String, List<Map<String, Object>>> tickPositions = new LinkedHashMap<>();
    private final List<Map<String, Object>> demLaneEvents = new ArrayList<>();
    private final Set<String> dedupEventKeys = new HashSet<>();

    @OnEntityCreated(classPattern = SINGLETON_CLASSES)
    public void onSingletonCreated(Context ctx, Entity e) {
        String n = e.getDtClass().getDtName();
        if ("CDOTAGamerulesProxy".equals(n)) gameRulesProxy = e;
        else if ("CDOTA_PlayerResource".equals(n)) playerResource = e;
    }

    @OnEntityDeleted(classPattern = SINGLETON_CLASSES)
    public void onSingletonDeleted(Context ctx, Entity e) {
        if (gameRulesProxy == e) gameRulesProxy = null;
        if (playerResource == e) playerResource = null;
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
            rawTime = Math.round((float) (tTick - pTicks) / 30.0f);
        } else {
            rawTime = Math.round(oldTime);
        }

        Float startFl = prop(gameRulesProxy, "m_pGameRules.m_flGameStartTime", null);
        if (gameStartTime == 0 && startFl != null && startFl > 0.0f) {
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

        int clockSec = rawTime - gameStartTime;
        if (clockSec < -75 || clockSec <= lastRecordedClockSec) return;
        lastRecordedClockSec = clockSec;

        List<Map<String, Object>> snaps = new ArrayList<>(10);
        Entities entities = ctx.getProcessor(Entities.class);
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
            latestPosBySlot.put(slot, new float[]{x, y});

            Map<String, Object> m = new LinkedHashMap<>();
            m.put("slot", slot);
            m.put("hero_id", heroId != null ? heroId : 0);
            m.put("x", x);
            m.put("y", y);
            m.put("hp", hp != null ? hp : 0);
            m.put("max_hp", maxHp != null ? maxHp : 1);
            m.put("mana", mana != null ? Math.round(mana) : 0);
            m.put("max_mana", maxMana != null ? Math.round(maxMana) : 1);
            m.put("alive", lifeState == null || lifeState == 0);
            m.put("level", level != null ? level : 1);
            snaps.add(m);
        }
        if (!snaps.isEmpty()) {
            tickPositions.put(String.valueOf(clockSec), snaps);
        }
    }

    @OnCombatLogEntry
    public void onCombatLog(Context ctx, CombatLogEntry cle) {
        try {
            if (cle.getType() == DOTA_COMBATLOG_TYPES.DOTA_COMBATLOG_GAME_STATE) {
                if (cle.getValue() == 5 && gameStartTime == 0) {
                    gameStartTime = Math.round(cle.getTimestamp());
                } else if (cle.getValue() == 6) {
                    postGame = true;
                }
                return;
            }
            if (gameStartTime == 0) return;
            int clockSec = Math.round(cle.getTimestamp()) - gameStartTime;
            if (clockSec < 0 || clockSec > 900) return;

            if (cle.getType() != DOTA_COMBATLOG_TYPES.DOTA_COMBATLOG_DAMAGE) return;
            String atk = cle.getAttackerName();
            String tgt = cle.getTargetName();
            if (atk == null || tgt == null) return;

            // 1. Neutral camp pull detection: neutral creep fights lane creep in first 10 min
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

            // 2. Stack timing hit detection (:51 ~ :56)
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

            // 3. Wave cutting / creep dragging behind enemy T1 tower (0:30 ~ 9:00)
            if (clockSec >= 30 && clockSec <= 540 && heroNameToSlot.containsKey(atk) && tgt.startsWith("npc_dota_creep_")) {
                int slot = heroNameToSlot.get(atk);
                boolean isRadHero = slot < 5;
                boolean isEnemyCreep = (isRadHero && tgt.contains("badguys")) || (!isRadHero && tgt.contains("goodguys"));
                if (isEnemyCreep) {
                    float[] pos = latestPosBySlot.get(slot);
                    if (pos != null) {
                        // Deep behind enemy offlane/safelane T1 towers in [64..192] grid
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
        // Check Zstandard magic bytes: 0x28 B5 2F FD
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

        Map<String, Object> root = new LinkedHashMap<>();
        root.put("game_start_time", processor.gameStartTime);
        root.put("tick_count", processor.tickPositions.size());
        root.put("tick_positions", processor.tickPositions);
        root.put("dem_lane_events", processor.demLaneEvents);

        try (FileWriter fw = new FileWriter(outFile, StandardCharsets.UTF_8)) {
            new Gson().toJson(root, fw);
        }
    }
}
