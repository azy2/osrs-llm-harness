/**
 * osrs-dps sidecar — headless JSON-lines interface to the OSRS Wiki DPS calculator.
 *
 * Protocol: one JSON request per line on stdin, one JSON response per line on
 * stdout. Responses are `{ok: true, id, result}` or `{ok: false, id, error}`.
 *
 * Request types:
 *   {type: 'ping'}
 *   {type: 'lookup_equipment', query: string}
 *   {type: 'resolve_equipment', equipment: EquipmentInput, style?: string}
 *   {type: 'lookup_monster', query: string}
 *   {type: 'calc',    loadouts: PlayerSpec[], monster: MonsterSpec,
 *    calcOpts?: {...}, include?: {details?: bool, hitDist?: bool}}
 *   {type: 'reverse', loadouts: PlayerSpec[], monster: MonsterSpec, include?: {details?: bool}}
 *   {type: 'ttk',     loadouts: PlayerSpec[], monster: MonsterSpec}
 *   {type: 'compare', axes: {x: string, y: string}, loadouts: PlayerSpec[], monster: MonsterSpec}
 *
 * PlayerSpec (all fields optional; unspecified = empty maxed player, no gear):
 *   name        string   loadout label
 *   skills      {atk?, def?, hp?, magic?, prayer?, ranged?, str?, mining?, herblore?}  (default 99)
 *   boosts      same keys as skills — raw boost deltas (default 0)
 *   potions     string[] e.g. ['super combat', 'ranging potion'] — per-stat max with `boosts`
 *   prayers     string[] e.g. ['piety', 'rigour'] (case-insensitive, spaces/underscores ignored)
 *   spell       string|null  e.g. 'fire surge' (needed for powered staves / manual casting)
 *   equipment   Either {slot: item} or an item[] with slots inferred. Item is a
 *               name, numeric item ID, or {name?, id?, version?, itemVars?}.
 *               Common human slot names are aliases (amulet→neck, chaps→legs).
 *   style       string   combat style name, e.g. 'lash' (default: Rapid for
 *               standard ranged weapons; first style for other categories)
 *   buffs       partial PlayerBuffs — onSlayerTask, inWilderness, kandarinDiary,
 *               chargeSpell, markOfDarknessSpell, forinthrySurge, soulreaperStacks,
 *               baAttackerLevel, chinchompaDistance, usingSunfireRunes
 *   attackSpeed number  tick speed override (default: computed from weapon)
 *
 * MonsterSpec: {name, version?} or {id}; optional `inputs` (merged over defaults:
 *   monsterCurrentHp, isFromCoxCm, toaInvocationLevel, toaPathLevel, partySize,
 *   partyMaxCombatLevel, partySumMiningLevel, partyMaxHpLevel, defenceReductions).
 *
 * Build: see build.sh (esbuild bundle against vendor/osrs-dps-calc).
 */

import * as readline from 'node:readline';
import merge from 'lodash.mergewith';
import { EquipmentPiece, Player, PlayerEquipment, PlayerSkills } from '@/types/Player';
import { Monster } from '@/types/Monster';
import PlayerVsNPCCalc from '@/lib/PlayerVsNPCCalc';
import NPCVsPlayerCalc from '@/lib/NPCVsPlayerCalc';
import Comparator, { CompareXAxis, CompareYAxis } from '@/lib/Comparator';
import { getMonsters, INITIAL_MONSTER_INPUTS } from '@/lib/Monsters';
import { calculateAttackSpeed, calculateEquipmentBonusesFromGear, getCanonicalItemId } from '@/lib/Equipment';
import { getCombatStylesForCategory, PotionMap } from '@/utils';
import { EquipmentCategory } from '@/enums/EquipmentCategory';
import { Prayer } from '@/enums/Prayer';
import Potion from '@/enums/Potion';
import { spells } from '@/types/Spell';
import equipmentJson from '../vendor/osrs-dps-calc/cdn/json/equipment.json';

const CALC_REV = 'c3831b09b78a24a639d04a1a45f484eaad810d00';

// ── Data ─────────────────────────────────────────────────────────────

const equipment = equipmentJson as EquipmentPiece[];
const monsters = getMonsters();

// ── Lookup helpers ───────────────────────────────────────────────────

function norm(s: string): string {
  return s.toLowerCase().replace(/[’']/g, '').replace(/[_-]+/g, ' ').replace(/\s+/g, ' ').trim();
}

function normVersion(s: string): string {
  return norm(s).replace(/[()#]/g, '').trim();
}

function equipmentDisplayName(e: EquipmentPiece): string {
  if (!e.version) return e.name;
  // Numeric charge versions are normally displayed parenthesized; versions
  // which already contain parentheses (e.g. Black mask (i) #(10)) are not.
  return `${e.name} ${e.version.startsWith('(') ? e.version : `(${e.version})`}`;
}

function combatSignature(e: EquipmentPiece): string {
  // These are all data fields consumed as combat stats. Name equality is also
  // required before this signature is used, so item-specific effects continue
  // to work. IDs/images/weight/version are representational only here.
  return JSON.stringify({
    slot: e.slot, speed: e.speed, category: e.category,
    bonuses: e.bonuses, offensive: e.offensive, defensive: e.defensive,
    isTwoHanded: e.isTwoHanded,
  });
}

function chooseEquivalent(candidates: EquipmentPiece[]): EquipmentPiece | null {
  if (candidates.length === 1) return candidates[0];
  if (candidates.length === 0) return null;

  // The calc's own EquipmentAliases table is authoritative about variants
  // which are identical in function. Prefer its canonical ID when every
  // candidate belongs to one alias family (glory charges, black-mask charges,
  // ornament kits, locked gear, and so on).
  const canonicalIds = new Set(candidates.map((e) => getCanonicalItemId(e.id)));
  if (canonicalIds.size === 1) {
    const canonicalId = candidates.map((e) => getCanonicalItemId(e.id))[0];
    return candidates.find((e) => e.id === canonicalId) ?? candidates[0];
  }

  // Prefer an explicitly usable state over an inactive/broken state even when
  // those states intentionally have different stats (e.g. charged vs inactive
  // Bow of faerdhinen). This is only considered among exact same-name rows.
  if (new Set(candidates.map((e) => norm(e.name))).size === 1) {
    const USABLE = ['', 'Normal', 'Active', 'Charged', 'Undamaged', 'Unpoisoned', 'Locked'];
    for (const version of USABLE) {
      const preferred = candidates.find((e) => e.version === version);
      if (preferred) return preferred;
    }
  }

  // Some newly-added cosmetic/charge variants may not have reached the alias
  // table yet. Auto-select only when their exact item names and every combat
  // data field are identical.
  if (new Set(candidates.map((e) => norm(e.name))).size === 1 &&
      new Set(candidates.map(combatSignature)).size === 1) {
    return candidates[0];
  }
  return null;
}

function levenshtein(a: string, b: string): number {
  const prev = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    let diagonal = prev[0];
    prev[0] = i;
    for (let j = 1; j <= b.length; j++) {
      const old = prev[j];
      prev[j] = Math.min(prev[j] + 1, prev[j - 1] + 1, diagonal + (a[i - 1] === b[j - 1] ? 0 : 1));
      diagonal = old;
    }
  }
  return prev[b.length];
}

function fuzzyScore(query: string, candidate: string): number {
  const a = norm(query), b = norm(candidate);
  const edit = 1 - levenshtein(a, b) / Math.max(a.length, b.length, 1);
  const at = new Set(a.split(' ')), bt = new Set(b.split(' '));
  const intersection = [...at].filter((t) => bt.has(t)).length;
  const union = new Set([...at, ...bt]).size;
  return 0.7 * edit + 0.3 * (intersection / Math.max(union, 1));
}

function versionMatches(actual: string, requested: string): boolean {
  return normVersion(actual) === normVersion(requested);
}

function findEquipment(
  nameOrId: string | number,
  version = '',
  expectedSlot?: keyof PlayerEquipment,
): EquipmentPiece {
  if (typeof nameOrId === 'number') {
    const item = equipment.find((e) => e.id === nameOrId);
    if (!item) throw new Error(`No equipment found for item id ${nameOrId}`);
    if (expectedSlot && item.slot !== expectedSlot) {
      throw new Error(`Equipment id ${nameOrId} (${item.name}) belongs in slot '${item.slot}', not '${expectedSlot}'`);
    }
    return item;
  }

  const name = nameOrId;
  const q = norm(name);
  const inSlot = (e: EquipmentPiece) => !expectedSlot || e.slot === expectedSlot;
  const hasVersion = (e: EquipmentPiece) => !version || versionMatches(e.version, version);

  // Accept the exact data name and the natural full display name. This makes
  // both "Amulet of glory" + version="3" and "Amulet of glory (3)" work.
  const exactNameAll = equipment.filter((e) => norm(e.name) === q && hasVersion(e));
  const exactDisplayAll = equipment.filter((e) => norm(equipmentDisplayName(e)) === q && hasVersion(e));
  const exactAll = exactNameAll.length > 0 ? exactNameAll : exactDisplayAll;
  const exact = exactAll.filter(inSlot);
  if (exactAll.length > 0 && exact.length === 0 && expectedSlot) {
    const actual = [...new Set(exactAll.map((e) => e.slot))].join(', ');
    throw new Error(`Equipment '${name}' belongs in slot '${actual}', not '${expectedSlot}'`);
  }
  const equivalent = chooseEquivalent(exact);
  if (equivalent) return equivalent;

  const sub = equipment.filter((e) => inSlot(e) && hasVersion(e) && norm(e.name).includes(q));
  const subEquivalent = chooseEquivalent(sub);
  if (subEquivalent) return subEquivalent;
  if (sub.length > 1) {
    const names = sub.slice(0, 10).map(equipmentDisplayName).join(', ');
    throw new Error(`Ambiguous equipment '${name}': ${sub.length} matches (${names}${sub.length > 10 ? ', ...' : ''}). Use lookup_equipment() or pass {name, version} to disambiguate.`);
  }

  // If the final word is a recognized name for the requested slot, try the
  // calculator's canonical slot noun. Existing exact names such as "Black
  // d'hide chaps" have already matched above; this fallback specifically fixes
  // plausible terminology differences such as "Mixed hide chaps" → "Mixed
  // hide legs".
  if (expectedSlot) {
    const words = q.split(' ');
    const finalAlias = SLOT_ALIASES[words.at(-1) ?? ''];
    if (finalAlias === expectedSlot && words.at(-1) !== expectedSlot) {
      words[words.length - 1] = expectedSlot;
      const terminologyMatches = equipment.filter((e) => inSlot(e) && hasVersion(e) && norm(e.name) === words.join(' '));
      const terminologyEquivalent = chooseEquivalent(terminologyMatches);
      if (terminologyEquivalent) return terminologyEquivalent;
    }
  }

  // Final typo correction, constrained by the caller's slot when available.
  const ranked = equipment
    .filter((e) => inSlot(e) && hasVersion(e))
    .map((e) => ({ item: e, score: fuzzyScore(name, e.name) }))
    .sort((a, b) => b.score - a.score);
  if (ranked.length > 0 && ranked[0].score >= 0.6 &&
      (ranked.length === 1 || ranked[0].score - ranked[1].score >= 0.08)) {
    return ranked[0].item;
  }

  if (version && exactNameAll.length === 0) {
    const versions = equipment.filter((e) => norm(e.name) === q).map((e) => e.version || '(none)');
    if (versions.length) {
      throw new Error(`No version '${version}' for '${name}'. Available version values: ${versions.join(', ')}`);
    }
  }
  const suggestions = ranked.slice(0, 5).filter((x) => x.score >= 0.35).map((x) => equipmentDisplayName(x.item));
  throw new Error(`No equipment found for '${name}'${version ? ` version '${version}'` : ''}` +
    (suggestions.length ? `. Did you mean: ${suggestions.join(', ')}?` : ''));
}

function findMonster(spec: { name?: string, version?: string, id?: number }): Omit<Monster, 'inputs'> {
  if (spec.id !== undefined) {
    const byId = monsters.filter((m) => m.id === spec.id);
    if (byId.length === 0) throw new Error(`No monster found for id ${spec.id}`);
    if (byId.length === 1 || !spec.version) return byId[0];
    const v = byId.find((m) => m.version === spec.version);
    if (v) return v;
  }
  if (!spec.name) throw new Error("MonsterSpec requires 'name' or 'id'");
  const q = norm(spec.name);
  const exact = monsters.filter((m) => norm(m.name) === q && (!spec.version || m.version === spec.version));
  const candidates = exact.length > 0 ? exact
    : monsters.filter((m) => norm(m.name).includes(q) && (!spec.version || m.version === spec.version));
  if (candidates.length === 0) throw new Error(`No monster found for '${spec.name}'`);
  if (candidates.length === 1) return candidates[0];
  if (!spec.version) {
    // Prefer the 'Standard' version when one exists, else the first entry.
    const std = candidates.find((m) => m.version === 'Standard');
    return std ?? candidates[0];
  }
  const names = candidates.slice(0, 10).map((c) => `${c.name} (${c.version || 'no version'})`).join(', ');
  throw new Error(`Ambiguous monster '${spec.name}': ${candidates.length} versions (${names}). Pass version to disambiguate.`);
}

// ── Enum name maps ───────────────────────────────────────────────────

function enumByName<T extends object>(e: T, label: string): (name: string) => T[keyof T] {
  return (name: string) => {
    const q = norm(name).replace(/ /g, '_').toUpperCase();
    if (q in e) {
      return (e as Record<string, T[keyof T]>)[q];
    }
    // Also try matching the display name (e.g. PotionMap's 'Super combat').
    throw new Error(`Unknown ${label} name: '${name}'. Expected one of: ${Object.keys(e).filter((k) => Number.isNaN(Number(k))).join(', ')}`);
  };
}

const prayerByName = enumByName(Prayer, 'prayer');

function potionByName(name: string): Potion {
  const q = norm(name);
  for (const [key, value] of Object.entries(PotionMap)) {
    if (norm((value as { name: string }).name) === q) return Number(key) as Potion;
  }
  try {
    return enumByName(Potion, 'potion')(name);
  } catch {
    throw new Error(`Unknown potion: '${name}'. Known potions: ${Object.values(PotionMap).map((p) => p.name).join(', ')}`);
  }
}

function spellByNameFuzzy(name: string) {
  const q = norm(name);
  const exact = spells.filter((s) => norm(s.name) === q);
  if (exact.length === 1) return exact[0];
  const sub = spells.filter((s) => norm(s.name).includes(q));
  if (sub.length === 1) return sub[0];
  if (sub.length > 1) {
    throw new Error(`Ambiguous spell '${name}': ${sub.slice(0, 10).map((s) => s.name).join(', ')}`);
  }
  throw new Error(`Unknown spell: '${name}'`);
}

// ── Player construction ──────────────────────────────────────────────

const EQUIPMENT_SLOTS: (keyof PlayerEquipment)[] = [
  'head', 'cape', 'neck', 'ammo', 'weapon', 'body', 'shield', 'legs', 'hands', 'feet', 'ring',
];

const SLOT_ALIASES: Record<string, keyof PlayerEquipment> = {
  torso: 'body', top: 'body', chest: 'body', chestplate: 'body', shirt: 'body',
  boots: 'feet', boot: 'feet',
  gloves: 'hands', glove: 'hands', bracelet: 'hands',
  helm: 'head', helmet: 'head', hat: 'head', mask: 'head',
  amulet: 'neck', necklace: 'neck',
  chaps: 'legs', pants: 'legs', trousers: 'legs', bottoms: 'legs', skirt: 'legs', platelegs: 'legs',
  arrows: 'ammo', arrow: 'ammo', bolts: 'ammo', bolt: 'ammo',
  offhand: 'shield', 'off hand': 'shield',
};

const SKILL_KEYS: (keyof PlayerSkills)[] = ['atk', 'def', 'hp', 'magic', 'prayer', 'ranged', 'str', 'mining', 'herblore'];

function emptyEquipment(): PlayerEquipment {
  return {
    head: null, cape: null, neck: null, ammo: null, weapon: null, body: null,
    shield: null, legs: null, hands: null, feet: null, ring: null,
  };
}

function emptyPlayer(name = 'Loadout 1'): Player {
  return {
    name,
    style: getCombatStylesForCategory(EquipmentCategory.NONE)[0],
    skills: {
      atk: 99, def: 99, hp: 99, magic: 99, prayer: 99, ranged: 99, str: 99, mining: 99, herblore: 99,
    },
    boosts: {
      atk: 0, def: 0, hp: 0, magic: 0, prayer: 0, ranged: 0, str: 0, mining: 0, herblore: 0,
    },
    equipment: emptyEquipment(),
    attackSpeed: 4,
    prayers: [],
    bonuses: {
      str: 0, ranged_str: 0, magic_str: 0, prayer: 0,
    },
    defensive: {
      stab: 0, slash: 0, crush: 0, magic: 0, ranged: 0,
    },
    offensive: {
      stab: 0, slash: 0, crush: 0, magic: 0, ranged: 0,
    },
    buffs: {
      potions: [],
      onSlayerTask: false,
      inWilderness: false,
      kandarinDiary: false,
      chargeSpell: false,
      markOfDarknessSpell: false,
      forinthrySurge: false,
      soulreaperStacks: 0,
      baAttackerLevel: 0,
      chinchompaDistance: 4,
      usingSunfireRunes: false,
    },
    spell: null,
  };
}

type EquipmentSpec = string | number | {
  name?: string;
  id?: number;
  version?: string;
  itemVars?: EquipmentPiece['itemVars'];
};
type EquipmentInput = Partial<Record<string, EquipmentSpec>> | EquipmentSpec[];

interface PlayerSpec {
  name?: string;
  skills?: Partial<PlayerSkills>;
  boosts?: Partial<PlayerSkills>;
  potions?: string[];
  prayers?: string[];
  spell?: string | null;
  equipment?: EquipmentInput;
  style?: string;
  buffs?: Partial<Player['buffs']>;
  attackSpeed?: number;
}

function itemFromSpec(itemSpec: EquipmentSpec, expectedSlot?: keyof PlayerEquipment): EquipmentPiece {
  if (typeof itemSpec === 'string' || typeof itemSpec === 'number') {
    return findEquipment(itemSpec, '', expectedSlot);
  }
  if (itemSpec.id === undefined && !itemSpec.name) {
    throw new Error("Equipment object requires 'id' or 'name'");
  }
  let item: EquipmentPiece;
  try {
    item = findEquipment(itemSpec.id ?? itemSpec.name!, itemSpec.version ?? '', expectedSlot);
  } catch (error) {
    // GIM/RuneLite occasionally reports a placeholder or newly-revised item ID
    // absent from the calc's pinned dataset. A supplied name remains a safe
    // fallback; exact IDs are still preferred whenever present.
    if (itemSpec.id === undefined || !itemSpec.name) throw error;
    item = findEquipment(itemSpec.name, itemSpec.version ?? '', expectedSlot);
  }
  return itemSpec.itemVars ? { ...item, itemVars: itemSpec.itemVars } : item;
}

function resolveEquipment(input?: EquipmentInput): PlayerEquipment {
  const resolved = emptyEquipment();
  if (!input) return resolved;
  const entries: [string | null, EquipmentSpec][] = Array.isArray(input)
    ? input.map((item) => [null, item])
    : Object.entries(input).filter((entry): entry is [string, EquipmentSpec] => entry[1] !== null && entry[1] !== undefined);

  for (const [rawSlot, itemSpec] of entries) {
    let requestedSlot: keyof PlayerEquipment | undefined;
    if (rawSlot !== null) {
      const slotName = norm(rawSlot);
      requestedSlot = (SLOT_ALIASES[slotName] ?? slotName) as keyof PlayerEquipment;
      if (!EQUIPMENT_SLOTS.includes(requestedSlot)) {
        throw new Error(`Unknown equipment slot '${rawSlot}'. Slots: ${EQUIPMENT_SLOTS.join(', ')}. Common aliases include amulet→neck, torso→body, chaps→legs, gloves→hands, and boots→feet.`);
      }
    }
    const item = itemFromSpec(itemSpec, requestedSlot);
    const slot = requestedSlot ?? item.slot;
    if (resolved[slot]) {
      throw new Error(`Two items resolved to slot '${slot}': '${resolved[slot]!.name}' and '${item.name}'`);
    }
    resolved[slot] = item;
  }
  return resolved;
}

function resolvedEquipmentSummary(eq: PlayerEquipment): Record<string, unknown> {
  return Object.fromEntries(EQUIPMENT_SLOTS
    .filter((slot) => eq[slot])
    .map((slot) => {
      const item = eq[slot]!;
      return [slot, { id: item.id, name: item.name, version: item.version || '', displayName: equipmentDisplayName(item) }];
    }));
}

function chooseCombatStyle(category: EquipmentCategory, requested?: string, hasSpell = false) {
  const styles = getCombatStylesForCategory(category);
  if (requested) {
    const q = norm(requested);
    // Prefer exact matches so "autocast" does not accidentally select
    // Defensive Autocast merely because it appears first.
    const match = styles.find((s) => [s.name, s.type, s.stance].some((v) => v !== null && norm(v) === q))
      ?? styles.find((s) => [s.name, s.type, s.stance].some((v) => v !== null && norm(v).includes(q)));
    if (!match) {
      throw new Error(`No style matching '${requested}' for weapon category '${category}'. Available: ${styles.map((s) => `${s.name} (${s.stance})`).join(', ')}`);
    }
    return match;
  }
  // Supplying a spell means the player is casting it, not making the weapon's
  // first melee attack. Manual casting is valid with every weapon category and
  // has the standard 5-tick cast speed. Callers can request Autocast (or
  // Defensive Autocast) explicitly when the equipped weapon supports it.
  if (hasSpell) return styles.find((s) => s.stance === 'Manual Cast')!;
  // The practical DPS default for ordinary ranged weapons is Rapid, not the
  // data list's first/Accurate style. Explicit style always wins.
  if ([EquipmentCategory.BOW, EquipmentCategory.CROSSBOW, EquipmentCategory.THROWN].includes(category)) {
    return styles.find((s) => s.stance === 'Rapid') ?? styles[0];
  }
  return styles[0];
}

function buildPlayer(spec: PlayerSpec, monster: Monster): Player {
  const p = emptyPlayer(spec.name);

  if (spec.skills) {
    for (const k of SKILL_KEYS) {
      if (spec.skills[k] !== undefined) p.skills[k] = spec.skills[k]!;
    }
  }

  p.equipment = resolveEquipment(spec.equipment);

  if (spec.prayers) p.prayers = spec.prayers.map(prayerByName);
  if (spec.spell) p.spell = spellByNameFuzzy(spec.spell);
  if (spec.buffs) p.buffs = merge({}, p.buffs, spec.buffs);

  // Potions: per-stat max of calculateFn deltas, then max with explicit boosts.
  const potions = (spec.potions ?? []).map(potionByName);
  p.buffs.potions = potions;
  const boosts: PlayerSkills = {
    atk: 0, def: 0, hp: 0, magic: 0, prayer: 0, ranged: 0, str: 0, mining: 0, herblore: 0,
  };
  for (const pot of potions) {
    const deltas = PotionMap[pot].calculateFn(p.skills);
    for (const [k, v] of Object.entries(deltas)) {
      const key = k as keyof PlayerSkills;
      if (v! > boosts[key]) boosts[key] = v!;
    }
  }
  if (spec.boosts) {
    for (const k of SKILL_KEYS) {
      if (spec.boosts[k] !== undefined) boosts[k] = Math.max(boosts[k], spec.boosts[k]!);
    }
  }
  p.boosts = boosts;

  // Computed stats from gear (unless the caller overrode them — not currently
  // part of the spec, but calculate* needs a fully-formed player first).
  const calculated = calculateEquipmentBonusesFromGear(p, monster);
  p.bonuses = calculated.bonuses;
  p.offensive = calculated.offensive;
  p.defensive = calculated.defensive;

  const category = p.equipment.weapon?.category ?? EquipmentCategory.NONE;
  p.style = chooseCombatStyle(category, spec.style, p.spell !== null);

  p.attackSpeed = spec.attackSpeed ?? calculateAttackSpeed(p, monster);
  return p;
}

function buildMonster(spec: { name?: string, version?: string, id?: number, inputs?: Partial<Monster['inputs']> }): Monster {
  const base = findMonster(spec);
  const monster = merge({}, base, { inputs: INITIAL_MONSTER_INPUTS }) as Monster;
  if (spec.inputs) monster.inputs = merge({}, monster.inputs, spec.inputs);
  // Default to the monster's real max HP, NOT the INITIAL_MONSTER_INPUTS seed
  // (monsterCurrentHp=150), which is truthy and defeats the fallback. Only an
  // explicit caller input (incl. a partial-HP value below max) overrides it.
  // See TOOLING_GAPS.md 2026-07-19 — every monster above 150 HP was being killed
  // at 150 HP for TTK purposes.
  monster.inputs.monsterCurrentHp = spec.inputs?.monsterCurrentHp ?? monster.skills.hp;
  return monster;
}

// ── Calc execution ───────────────────────────────────────────────────

function calcOne(p: Player, monster: Monster, calcOpts: Record<string, unknown>, include: Record<string, unknown>) {
  const calc = new PlayerVsNPCCalc(p, monster, {
    loadoutName: p.name || 'loadout',
    detailedOutput: Boolean(include.details),
    disableMonsterScaling: Boolean(calcOpts.disableMonsterScaling),
    usingSpecialAttack: Boolean(calcOpts.usingSpecialAttack),
  });
  const specCalc = calc.getSpecCalc();
  const result: Record<string, unknown> = {
    name: p.name,
    maxHit: calc.getDistribution().getMax(),
    expectedHit: calc.getDistribution().getExpectedDamage(),
    maxAttackRoll: calc.getMaxAttackRoll(),
    npcDefRoll: calc.getNPCDefenceRoll(),
    accuracy: calc.getHitChance(),
    dps: calc.getDps(),
    ttkSeconds: calc.getTtk(),
    attackSpeedTicks: p.attackSpeed,
    combatStyle: { name: p.style.name, type: p.style.type, stance: p.style.stance },
    spell: p.spell?.name ?? null,
    resolvedEquipment: resolvedEquipmentSummary(p.equipment),
    userIssues: calc.userIssues,
  };
  if (include.hitDist) {
    result.hitDist = calc.getDistribution().asHistogram(Boolean(calcOpts.hitDistHideMisses));
  }
  if (include.details) result.details = calc.details;
  if (specCalc) {
    result.spec = {
      accuracy: specCalc.getHitChance(),
      maxHit: specCalc.getMax(),
      expectedHit: specCalc.getExpectedDamage(),
      momentDps: specCalc.getDps(),
      fullDps: specCalc.getSpecDps(),
    };
    if (include.hitDist) {
      (result.spec as Record<string, unknown>).hitDist = specCalc.getDistribution().asHistogram(Boolean(calcOpts.hitDistHideMisses));
    }
    if (include.details) (result.spec as Record<string, unknown>).details = specCalc.details;
  }
  return result;
}

function reverseOne(p: Player, monster: Monster, calcOpts: Record<string, unknown>, include: Record<string, unknown>) {
  const calc = new NPCVsPlayerCalc(p, monster, {
    loadoutName: p.name || 'loadout',
    detailedOutput: Boolean(include.details),
    disableMonsterScaling: Boolean(calcOpts.disableMonsterScaling),
  });
  const result: Record<string, unknown> = {
    name: p.name,
    npcMaxHit: calc.getDistribution().getMax(),
    npcMaxAttackRoll: calc.getNPCMaxAttackRoll(),
    npcAccuracy: calc.getHitChance(),
    npcDps: calc.getDps(),
    playerDefRoll: calc.getPlayerDefenceRoll(),
    avgDmgTaken: calc.getAverageDamageTaken(),
    combatStyle: { name: p.style.name, type: p.style.type, stance: p.style.stance },
    resolvedEquipment: resolvedEquipmentSummary(p.equipment),
    userIssues: calc.userIssues,
  };
  if (include.details) result.npcDetails = calc.details;
  return result;
}

const X_AXIS: Record<string, CompareXAxis> = Object.fromEntries(
  Object.keys(CompareXAxis).filter((k) => Number.isNaN(Number(k))).map((k) => [norm(k).replace(/ /g, '_'), (CompareXAxis as unknown as Record<string, CompareXAxis>)[k]]),
);
const Y_AXIS: Record<string, CompareYAxis> = Object.fromEntries(
  Object.keys(CompareYAxis).filter((k) => Number.isNaN(Number(k))).map((k) => [norm(k).replace(/ /g, '_'), (CompareYAxis as unknown as Record<string, CompareYAxis>)[k]]),
);

// ── Request dispatch ─────────────────────────────────────────────────

function buildLoadouts(specs: PlayerSpec[], monster: Monster): Player[] {
  return specs.map((s, i) => {
    const p = buildPlayer(s, monster);
    if (!p.name || p.name === 'Loadout 1') p.name = s.name ?? `Loadout ${i + 1}`;
    return p;
  });
}

function handle(req: Record<string, any>): unknown {
  switch (req.type) {
    case 'ping':
      return { status: 'pong', calcRev: CALC_REV };

    case 'lookup_equipment': {
      const query = String(req.query ?? '');
      const q = norm(query);
      const limit = Number(req.limit ?? 15);
      let ranked = equipment
        .filter((e) => norm(e.name).includes(q) || norm(equipmentDisplayName(e)).includes(q))
        .map((item) => ({ item, score: norm(item.name) === q || norm(equipmentDisplayName(item)) === q ? 1 : fuzzyScore(query, item.name) }));
      if (ranked.length === 0) {
        ranked = equipment.map((item) => ({ item, score: fuzzyScore(query, item.name) }))
          .filter((x) => x.score >= 0.35);
      }
      ranked.sort((a, b) => b.score - a.score || a.item.name.localeCompare(b.item.name));
      const matches = ranked.slice(0, limit).map(({ item: e, score }) => {
        const sameName = equipment.filter((other) => norm(other.name) === norm(e.name));
        return {
          id: e.id, name: e.name, displayName: equipmentDisplayName(e), version: e.version,
          slot: e.slot, category: e.category, speed: e.speed,
          score: Math.round(score * 1000) / 1000,
          autoResolvable: chooseEquivalent(sameName) !== null,
          input: { id: e.id },
        };
      });
      return { matches };
    }

    case 'resolve_equipment': {
      const resolved = resolveEquipment(req.equipment);
      const category = resolved.weapon?.category ?? EquipmentCategory.NONE;
      const style = chooseCombatStyle(category, req.style);
      return {
        equipment: resolvedEquipmentSummary(resolved),
        style: { name: style.name, type: style.type, stance: style.stance },
        availableStyles: getCombatStylesForCategory(category).map((s) => s.name),
      };
    }

    case 'lookup_monster': {
      const q = norm(String(req.query ?? ''));
      const matches = monsters
        .filter((m) => norm(m.name).includes(q))
        .slice(0, Number(req.limit ?? 15))
        .map((m) => ({
          id: m.id, name: m.name, version: m.version, combat: m.skills, attributes: m.attributes,
        }));
      return { matches };
    }

    case 'calc':
    case 'reverse':
    case 'ttk': {
      if (!req.monster) throw new Error("request requires 'monster'");
      if (!Array.isArray(req.loadouts) || req.loadouts.length === 0) {
        throw new Error("request requires 'loadouts' (non-empty array of PlayerSpec)");
      }
      const monster = buildMonster(req.monster);
      const loadouts = buildLoadouts(req.loadouts, monster);
      const calcOpts = req.calcOpts ?? {};
      const include = req.include ?? {};
      const results = loadouts.map((p) => {
        if (req.type === 'calc') return calcOne(p, monster, calcOpts, include);
        if (req.type === 'reverse') return reverseOne(p, monster, calcOpts, include);
        const calc = new PlayerVsNPCCalc(p, monster, { loadoutName: p.name || 'loadout' });
        return {
          name: p.name,
          ttkSecondsExpected: calc.getTtk(),
          ttkDistSeconds: Object.fromEntries(calc.getTtkDistribution()),
          combatStyle: { name: p.style.name, type: p.style.type, stance: p.style.stance },
          resolvedEquipment: resolvedEquipmentSummary(p.equipment),
        };
      });
      return {
        monster: { id: monster.id, name: monster.name, version: monster.version, hp: monster.inputs.monsterCurrentHp },
        results,
      };
    }

    case 'compare': {
      if (!req.axes?.x || !req.axes?.y) throw new Error("compare requires axes: {x, y}");
      const x = X_AXIS[norm(String(req.axes.x)).replace(/ /g, '_')];
      const y = Y_AXIS[norm(String(req.axes.y)).replace(/ /g, '_')];
      if (x === undefined) throw new Error(`Unknown compare x axis '${req.axes.x}'. Options: ${Object.keys(X_AXIS).join(', ')}`);
      if (y === undefined) throw new Error(`Unknown compare y axis '${req.axes.y}'. Options: ${Object.keys(Y_AXIS).join(', ')}`);
      const monster = buildMonster(req.monster);
      const loadouts = buildLoadouts(req.loadouts, monster);
      const comparator = new Comparator(loadouts, monster, x, y);
      const [entries, domainMax] = comparator.getEntries();
      return { entries, domainMax };
    }

    default:
      throw new Error(`Unknown request type '${req.type}'. Types: ping, lookup_equipment, resolve_equipment, lookup_monster, calc, reverse, ttk, compare`);
  }
}

// ── Main loop ────────────────────────────────────────────────────────

// Idle self-timeout: the process exits after DPS_SIDECAR_IDLE_MS with no
// requests (default 10 min; 0 disables). The parent dying already kills us
// via stdin EOF — this bounds lifetime when the parent lingers (REPLs,
// notebooks, forgotten sessions).
const IDLE_TIMEOUT_MS = Number(process.env.DPS_SIDECAR_IDLE_MS ?? 10 * 60 * 1000);
let idleTimer: NodeJS.Timeout | null = null;
function bumpIdleTimer(): void {
  if (idleTimer) clearTimeout(idleTimer);
  if (IDLE_TIMEOUT_MS > 0) {
    idleTimer = setTimeout(() => process.exit(0), IDLE_TIMEOUT_MS);
    if (idleTimer.unref) idleTimer.unref();
  }
}
bumpIdleTimer();

const rl = readline.createInterface({ input: process.stdin, terminal: false });

rl.on('line', (line: string) => {
  bumpIdleTimer();
  const trimmed = line.trim();
  if (!trimmed) return;
  let req: Record<string, any>;
  try {
    req = JSON.parse(trimmed);
  } catch (e) {
    process.stdout.write(`${JSON.stringify({ ok: false, error: `Invalid JSON: ${(e as Error).message}` })}\n`);
    return;
  }
  try {
    const result = handle(req);
    process.stdout.write(`${JSON.stringify({ ok: true, id: req.id ?? null, result })}\n`);
  } catch (e) {
    process.stdout.write(`${JSON.stringify({ ok: false, id: req.id ?? null, error: (e as Error).message })}\n`);
  }
});
