# Dota 2 个人长期数据分析与 4 号位冲分教练系统

专为玩家 **`R U OK?` (`173389887`)** 定制的本地持久化 Dota 2 分析与成长追踪系统（当前基线：万古流芳 1 → 阶段目标：超凡入圣 1，主修 4 号位）。

## 核心特性

1. **双轨长期数据存储（永不丢失）**
   - **结构化数据库**：`data/dota_history.db`（SQLite，支持增量去重同步、周期快照归档、阶段训练目标追踪）与 `data/raw/` 原始对局归档。
   - **人类可读成长账本**：`journal/growth_log.md`（按周期持续追加指标基线、核心短板与目标验收状态）与 `journal/milestones.json`。
2. **智能队列与模式过滤**
   - 自动拉取 `significant=0` 全量历史，**剔除**游廊 RPG、官方活动模式（如 `game_mode=19`）、加速模式及 `<10 分钟` 异常重开局；
   - **完整保留**单排天梯、组排开黑天梯、普通匹配以及**房间对黑 / 职业联赛 / 队长模式（如阿哇杯）**，并按场景独立拆解胜率与表现。
3. **三层科学对标体系（适配 7.42 最新版本）**
   - **第一层**：与过去的自己纵向对比（10 场滚动均线 + 前后半程切片 + 跨周期快照对比）。
   - **第二层**：OpenDota 英雄百分位定量标尺（针对风行者、森海飞霞等摇摆英雄自动校准 4 号位经济分位）。
   - **第三层**：本地 `reference/hero_guides/` 高分段（7k~8.5k）4 号位版本标杆模板（覆盖**邪影芳灵、天涯墨客、森海飞霞、风行者**在 7.42 版本的新装备路线如精华蒸馏器、圣化裹布、血腥投石索及实战站位纪律）。

---

## 日常使用命令

在当前目录打开终端执行：

```powershell
# 1. 打完新比赛后：增量同步最新有效对局入库
python main.py sync

# 2. (推荐) 对最近 10 天内的新天梯对局触发 OpenDota 录像深度解析，获取完整买装时间轴、眼位与分路细节
python main.py sync --parse-recent

# 3. 生成最新交互式 HTML 仪表盘、深度复盘报告，并自动追加记录到 journal/growth_log.md
python main.py report --tag 2027-01-10_phase2

# 4. 查看四大标杆 4 号位英雄的高分段版本模板
python main.py guide

# 5. 跨阶段对比两个快照的进步幅度
python main.py compare --from 2026-12-25_baseline_60g --to 2027-01-10_phase2

# 6. 一键导出全量历史 CSV 与 JSON 长期备份 (保存至 data/exports/)
python main.py export
```

## 运行单元测试

```powershell
python -m unittest discover -s tests -v
```
