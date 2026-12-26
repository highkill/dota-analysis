# Dota 2 个人长期数据分析与 4 号位战术深度复盘系统 (V2 六模块双擎版)

专为玩家 **`R U OK?` (`173389887`)** 定制的本地持久化 Dota 2 分析与成长追踪系统（万古流芳 1 → 超凡入圣 1，主修 4 号位，完整适配 **7.42 最新版本**）。

---

## 一、 六模块高内聚解耦架构

1. **模块 1 · 数据处理模块 (`src/ingestion/` & `tools/clarity_extractor/`)**
   - 异构源标准化为纯事实 `RawMatchBundle`（自动标注 `L3_DEM` / `L2_PARSED` / `L1_BASIC` 数据等级）。
   - 支持**免安装便携版 JDK 21 + Clarity 5.2.1 原生 `.dem` 录像解析**：优先扫描本地 Steam `replays/`，未命中则自动从完美世界国服 / Valve CDN 下载解压 `.dem.bz2`，提取每秒 10 英雄坐标/血蓝与对线拉野、勾兵事件。
2. **模块 2 · 中间特征处理模块 (`src/features/`)**
   - 单一事实源派生战术领域对象 `MatchFeatureBundle`：包含 7.42 地图几何分区（`map_geometry.py`）、对线过程类 `LaningProcess`、游走节点类 `RotationTimeline`、**完整团战过程类 `TeamfightEpisode`**、死亡五维快照 `DeathContext`、眼位生命周期 `WardLifecycle` 与逐分钟顺/均/逆风切片 `MinuteMacroSlice`。
3. **模块 3 · 分析策略与 Coach Skill 模块 (`src/strategies/` & `.agent/skills/dota-pos4-coach/`)**
   - 可插拔策略注册表 `StrategyRegistry` + 项目级 Antigravity Coach Skill，完整覆盖**六阶段过程复盘**与**五大 4 号位实战局势**：
     - **专项 A**：对线劣势何时果断弃线游走（抓“死赖坐牢”与“未拉野裸奔弃线”）
     - **专项 B**：顺风局压制（`≥+3k` 敌方野区侵略眼比例、半场驻留率、赢团 65s 资源转化、防无盾冲高地送翻盘）
     - **专项 C**：均势局抓机会（`±3k` 关键装到手第一波开雾响应延迟、资源刷新前 30s 落位、推线造多打少）
     - **专项 D**：逆风局运营与出装（`≤-3k` 远距离清危险线抠钱、闲逛空窗期审计、蹲核心破雾、按敌方威胁动态转 2k 救人装）
     - **专项 E**：外塔掉光后的暗图安全做眼（抓孤身进黑区 20s 内暴毙与固定高台秒被反眼）
   - 对称输出 **【继续保持的高光优势 (`STRENGTH`)】** 与 **【两层因果短板 + 反事实推演 + 下把微习惯 (`WEAKNESS`)】**。
4. **模块 4 · 结果组装与防幻觉校验模块 (`src/assemblers/`)**
   - 内置 `ReviewFactVerifier` 强制核对所有时间戳防幻觉；渲染纯离线 **SVG 战术迷你地图**（0-10m 走位热区 + 真假眼存活/被反标记）、V2 交互式仪表盘、单场独立万字精讲页及双向长期成长账本。
5. **模块 5 · 数据库与冷热生命周期模块 (`src/database/`)**
   - 统一 `MatchRepository` 接口实现**冷热双存储分离**：
     - **永久轻量主库 (`data/dota_history.db`，进 Git)**：永久保留全量场次的全局指标、各策略评分、周期快照与训练目标。
     - **滑动窗口明细仓 (`data/detail_store/`，本地高速)**：自动执行 `RetentionPolicy(keep_recent_full=10, sample_every_n=5)`（近 10 场全量保留 + 更早场次每 5 场抽样留 1 场 + `Pinned` 收藏局永久豁免）。
6. **模块 6 · 主流程编排与 CLI 入口 (`src/pipelines/` & `main.py`)**

---

## 二、 常用命令

```powershell
# 1. 增量同步最新有效对局并自动执行冷热分层存储 (可附加 --with-dem-top 3 自动解析最近3场 .dem)
python main.py sync
python main.py sync --parse-recent

# 2. 生成 V2 交互式总仪表盘、4场代表局六阶段精讲与双向成长账本 (附加 --with-dem 自动拉取 .dem 执行 L3 帧级解析)
python main.py report --tag 2026-12-26_v2_deep --with-dem

# 3. 针对任意单场比赛生成独立万字级六阶段精讲页并加入收藏免淘汰保护
python main.py review --match 9159817415 --with-dem --pin

# 4. 手动执行冷热存储清理 / 查看 7.42 标杆 / 跨周期对比 / 导出 CSV&JSON 备份
python main.py cleanup
python main.py guide
python main.py compare
python main.py export
```

## 三、 模块化单元测试套件

```powershell
python -m unittest discover -s tests -v
```
