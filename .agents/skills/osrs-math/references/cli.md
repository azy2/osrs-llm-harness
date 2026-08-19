# osrs_math CLI reference

Run commands as `python -m osrs_math <command>`.

## Probability and counts

```sh
python -m osrs_math chance 1/512 1000
python -m osrs_math kills 1/512
python -m osrs_math kills 1/512 --median
python -m osrs_math kills 1/512 --conf 0.95
python -m osrs_math dry 1/512 2000
python -m osrs_math count 2 1/750 1500
```

Rates may contain thousands separators, so `1/1,024` is valid.

## Sets

```sh
python -m osrs_math set 6 1/192
python -m osrs_math set 6 1/192 --median
python -m osrs_math set 6 1/192 --conf 0.95
python -m osrs_math set 12 1/56 --dup-protection
python -m osrs_math set-compare 12 1/56
```

## XP and levels

```sh
python -m osrs_math xp 85
python -m osrs_math level 5000000
python -m osrs_math to 72 85
python -m osrs_math time 72 85 50000
python -m osrs_math progress 5000000 99
```

## Farming yield

```sh
python -m osrs_math yield 150 210 99 --lives 5
python -m osrs_math yield 39 80 99 --lives 6 --secateurs --kandarin hard
```

## Drops and banked Prayer XP

These commands fetch Wiki data through the cached `osrswiki` client.

```sh
python -m osrs_math drops "Abyssal demon" \
  -s "Weapons and armour" --kills 1000
python -m osrs_math drops "Abyssal demon" --kills 1000 --high-alch

python -m osrs_math banked-prayer "Lunar Chest" \
  -s "Standard loot" --kills 320 --method chaos_temple --save
python -m osrs_math banked-prayer "Lunar Chest" \
  -s "Standard loot" --kills 320 --method libation_sunfire
```

Each entry's `rolls` field is used by default. Supply `--rolls` only to replace
that value intentionally.

## Achievement diaries

These commands query the live account through `GIMClient`.

```sh
python -m osrs_math diary
python -m osrs_math diary lum
python -m osrs_math diary kourend
```
