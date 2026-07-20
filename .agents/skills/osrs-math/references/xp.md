# XP and Tick Reference

### `xp` — XP & level math (universal table)

```python
m.xp_for_level(85)          # → 3,258,594
m.level_for_xp(5_000_000)  # → 89
m.xp_for_virtual_level(120)  # → 104,273,167 (beyond 99)
m.virtual_level_for_xp(104_273_167)  # → 120
m.xp_between(72, 85)        # → 2,359,337 (direction-agnostic)
m.xp_remaining(5_000_000, 99)

m.actions_to_level(cur_xp, target_xp, xp_per_action)
m.hours_to_level(cur_xp, target_xp, xp_per_hour)
m.time_to_level(cur_xp, target_level, xp_per_hour)  # → {hours, minutes, seconds}
# pass xp_per_action= to also get 'actions' (an action count needs it; XP/hr alone is not enough)
m.xp_progress(xp, target_level)  # → {current_level, xp_into_level, percent_into_level, ...}
m.xp_table(start=1, end=99, xp_per_action=None)  # → list of rows

m.plan(current_level, target_level, xp_per_hour, hours_per_day=None, xp_per_action=None)
# → {current/target level+xp, xp_needed, hours, days, summary}
m.planning_summary(current_xp, target_level, xp_per_hour, action_name="actions")

m.format_xp(13034431)     # "13,034,431"
m.format_hours(0.25)      # "15m"
# Constants: MAX_LEVEL=99, XP_CAP=200_000_000, LEVEL_99_XP=13_034_431, LEVEL_92_XP=6_517_253
```

### `ticks` — the 0.6-second game clock

Everything in OSRS runs on the game tick. Converting between ticks, actions, and wall-clock time is one of the most repeated calculations in the game.

```python
m.TICK_SECONDS                  # 0.6
m.TICKS_PER_HOUR                # 6000
m.ticks_to_seconds(100)         # → 60.0
m.seconds_to_ticks(60)          # → 100.0
m.ticks_to_minutes / ticks_to_hours
m.actions_per_hour(3)           # 3-tick action → 2000.0
m.per_hour(87.5, 3)             # 87.5 XP per 3-tick action → 175,000 XP/hr
m.time_for_actions(2000, 3)     # seconds for 2000 3-tick actions → 3600.0
```
