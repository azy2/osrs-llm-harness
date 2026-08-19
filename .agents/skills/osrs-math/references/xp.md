# XP and tick reference

## XP and levels

The XP table is universal and supports virtual levels beyond 99.

```python
m.xp_for_level(85)                       # 3,258,594
m.level_for_xp(5_000_000)                # 89
m.xp_for_virtual_level(120)              # 104,273,167
m.virtual_level_for_xp(104_273_167)      # 120
m.xp_between(72, 85)                     # 2,359,337
m.xp_remaining(5_000_000, 99)

m.actions_to_level(cur_xp, target_xp, xp_per_action)
m.hours_to_level(cur_xp, target_xp, xp_per_hour)
m.time_to_level(cur_xp, target_level, xp_per_hour)
m.xp_progress(xp, target_level)
m.xp_table(start=1, end=99, xp_per_action=None)

m.plan(
    current_level,
    target_level,
    xp_per_hour,
    hours_per_day=None,
    xp_per_action=None,
)
m.planning_summary(
    current_xp,
    target_level,
    xp_per_hour,
    action_name="actions",
)

m.format_xp(13_034_431)                  # "13,034,431"
m.format_hours(0.25)                     # "15m"
```

Pass `xp_per_action` when an action count is required; XP per hour alone cannot
produce one.

Constants include `MAX_LEVEL`, `XP_CAP`, `LEVEL_99_XP`, and `LEVEL_92_XP`.

## Game ticks

One game tick is 0.6 seconds, or 6,000 ticks per hour.

```python
m.TICK_SECONDS
m.TICKS_PER_HOUR
m.ticks_to_seconds(100)       # 60.0
m.seconds_to_ticks(60)        # 100.0
m.ticks_to_minutes(...)
m.ticks_to_hours(...)
m.actions_per_hour(3)         # 2,000.0
m.per_hour(87.5, 3)           # 175,000 XP/hour
m.time_for_actions(2000, 3)   # 3,600 seconds
```
