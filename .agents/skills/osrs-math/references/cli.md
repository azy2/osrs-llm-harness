# osrs_math CLI Reference

### CLI — `python -m osrs_math <command>`

```bash
# Probability
python -m osrs_math chance 1/512 1000        # P(≥1 in 1000 kills)
python -m osrs_math kills 1/512              # expected/median/95%/99%
python -m osrs_math kills 1/512 --median    # just the median
python -m osrs_math kills 1/512 --conf 0.95
python -m osrs_math dry 1/512 2000          # dry-streak odds + unlucky percentile
python -m osrs_math count 2 1/750 1500       # P(≥2 in 1500 games)

# Sets / coupon collector
python -m osrs_math set 6 1/192            # Barrows full set (expected/median/95%)
python -m osrs_math set 6 1/192 --median
python -m osrs_math set 6 1/192 --conf 0.95
python -m osrs_math set 12 1/56 --dup-protection   # Moons
python -m osrs_math set-compare 12 1/56   # how much dup protection helps

# XP / level
python -m osrs_math xp 85                   # XP for level 85
python -m osrs_math level 5000000           # level at 5M XP
python -m osrs_math to 72 85                # XP between levels
python -m osrs_math time 72 85 50000        # hours at 50k XP/hr
python -m osrs_math progress 5000000 99     # progress report

# Farming interpolation
python -m osrs_math yield 150 210 99 --lives 5
python -m osrs_math yield 39 80 99 --lives 6 --secateurs --kandarin hard

# Drops (fetches from osrswiki, cached)
python -m osrs_math drops "Abyssal demon" -s "Weapons and armour" --kills 1000
python -m osrs_math drops "Abyssal demon" --kills 1000 --high-alch   # alch value instead of GE

# Banking (fetches from osrswiki, cached)
python -m osrs_math banked-prayer "Lunar Chest" -s "Standard loot" \
    --kills 320 --method chaos_temple --save
python -m osrs_math banked-prayer "Lunar Chest" -s "Standard loot" \
    --kills 320 --method libation_sunfire   # Varlamore shard prayer (incl. Sun-kissed + shards)
# (--rolls defaults to each entry's own rolls field; pass it only to override)

# Rates accept thousands separators: `python -m osrs_math kills 1/1,024` works.

# Achievement Diary (live GIMClient)
python -m osrs_math diary              # all 12 regions: tier completion summary
python -m osrs_math diary lum          # Lumbridge & Draynor: per-tier + incomplete tasks
python -m osrs_math diary kourend      # fuzzy region match
```

---
