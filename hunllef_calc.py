"""Estimate Corrupted Hunllef TTK, incoming damage, and food usage.

The offensive hit distributions come from ``osrsdps.DpsClient``. Incoming
accuracy is reconstructed from the calculator's audited player defence rolls
and live-Wiki Hunllef constants because the pinned reverse calculator currently
has no offensive model for Corrupted Hunllef.

The simulation assumes correct protection prayers, no avoidable damage, six
attacks per weapon switch, and a conservative three-tick attack delay for every
paddlefish eaten.
"""

import math
import random
import statistics

from osrsdps import DpsClient

D=DpsClient()
TIERS={
 1:{'ids':(23840,23843,23846),'max':13,'def':166,'pray_bonus':9},
 2:{'ids':(23841,23844,23847),'max':10,'def':224,'pray_bonus':12},
 3:{'ids':(23842,23845,23848),'max':8,'def':284,'pray_bonus':15},
}
STATS={
 'current 71R/83M/72D/78H':(71,83,72,78),
 '80R/85M/80D/85H':(80,85,80,85),
 '85R/90M/85D/90H':(85,90,85,90),
 '90R/95M/90D/95H':(90,95,90,95),
}
PRAYS={
 'standard':(('steel skin','eagle eye'),('steel skin','mystic might'),.15,.15,.15),
 'upgraded':(('steel skin','deadeye'),('steel skin','mystic vigour'),.20,.18,.18),
}
# values: bow prayers, staff prayers, total defence boost, new magic boost, bow boost handled calc

def dist(row):
 return [(int(x['name']),x['value']) for x in row['hitDist']]

def calc_one(stats,tier,pset):
 r,m,d,h=stats; ids=TIERS[tier]['ids']; bp,mp,_,_,_=PRAYS[pset]
 common={'skills':{'ranged':r,'magic':m,'def':d,'hp':h,'prayer':63},
         'equipment':{'head':ids[0],'body':ids[1],'legs':ids[2]}}
 bow=D.calc({**common,'name':'bow','equipment':{**common['equipment'],'weapon':23857},'prayers':list(bp),'style':'rapid'}, {'name':'Corrupted Hunllef'},include={'hitDist':True,'details':True})['results'][0]
 staff=D.calc({**common,'name':'staff','equipment':{**common['equipment'],'weapon':23854},'prayers':list(mp)}, {'name':'Corrupted Hunllef'},include={'hitDist':True,'details':True})['results'][0]
 return bow,staff

def hunllef_accuracy(stats,tier,pset,boss_style,weapon_style):
 r,m,d,h=stats; bonus=TIERS[tier]['def']; _,_,def_boost,magic_boost,_=PRAYS[pset]
 # Staff prayer boosts magic; bow prayer does not. Both upgraded prayers add defence.
 deff=math.floor(d*(1+def_boost))
 if boss_style=='range':
  effective=deff+8
 else:
  mage_eff=math.floor(m*(1+magic_boost)) if weapon_style=='staff' else m
  effective=math.floor(mage_eff*.7)+math.floor(deff*.3)+8
 defense_roll=effective*(bonus+64)
 attack_roll=(240+9)*(90+64) # live Wiki stats and formula
 if attack_roll>defense_roll:
  acc=1-(defense_roll+2)/(2*(attack_roll+1))
 else:
  acc=attack_roll/(2*(defense_roll+1))
 return acc,defense_roll

def sampler(dp):
 vals=[x for x,p in dp]; weights=[p for x,p in dp]
 return lambda: random.choices(vals,weights=weights,k=1)[0]

def simulate(stats,tier,pset,bow,staff,n=20000,seed=1):
 random.seed(seed)
 sb,ss=sampler(dist(bow)),sampler(dist(staff))
 maxinc=TIERS[tier]['max']; hpmax=stats[3]
 results=[]
 for _ in range(n):
  hp=hpmax; boss=1000; t=0; nextp=0; nextn=5; pattacks=0; nattack=0; fish=0; damage=0
  # Full standard food; eat immediately at <=20. Every fish adds a conservative 3 ticks to the attack timer.
  while boss>0 and t<2000:
   t=min(nextp,nextn)
   if nextn==t:
    boss_style='range' if (nattack//4)%2==0 else 'magic'
    weapon_style='bow' if (pattacks//6)%2==0 else 'staff'
    acc,_=hunllef_accuracy(stats,tier,pset,boss_style,weapon_style)
    dmg=random.randint(0,maxinc) if random.random()<acc else 0
    hp-=dmg; damage+=dmg; nattack+=1; nextn+=5
    if hp<=0: break
    # Eat right after incoming damage. This can be done during weapon cooldown, but conservatively adds 3 full ticks.
    if hp<=20:
     hp=min(hpmax,hp+20); fish+=1; nextp+=3
   if nextp==t and hp>0:
    weapon_style='bow' if (pattacks//6)%2==0 else 'staff'
    boss-=sb() if weapon_style=='bow' else ss()
    pattacks+=1; nextp+=4
  results.append((t*.6,fish,damage,hp>0 and boss<=0))
 return results

allrows={}
for label,stats in STATS.items():
 for ps in PRAYS:
  for tier in TIERS:
   bow,staff=calc_one(stats,tier,ps)
   assert not bow['userIssues'] and not staff['userIssues']
   rows=simulate(stats,tier,ps,bow,staff)
   times=[x[0] for x in rows if x[3]]; fish=[x[1] for x in rows if x[3]]; dmg=[x[2] for x in rows if x[3]]
   def q(a,p): return sorted(a)[round((len(a)-1)*p)]
   allrows[label,ps,tier]={
    'bow':bow,'staff':staff,'avgdps':(bow['dps']+staff['dps'])/2,
    'rawttk_approx':1000/((bow['dps']+staff['dps'])/2),
    'time_mean':statistics.mean(times),'time_p90':q(times,.9),'time_p95':q(times,.95),
    'fish_mean':statistics.mean(fish),'fish_p90':q(fish,.9),'fish_p95':q(fish,.95),
    'p20':sum(x<=20 for x in fish)/len(fish),'p23':sum(x<=23 for x in fish)/len(fish),
    'dmg_mean':statistics.mean(dmg),
    'accs':{a+b:hunllef_accuracy(stats,tier,ps,a,b)[0] for a in ('range','magic') for b in ('bow','staff')},
   }

for label in STATS:
 print('\n###',label)
 for ps in PRAYS:
  print(' ',ps)
  for tier in TIERS:
   x=allrows[label,ps,tier]; b=x['bow']; s=x['staff']
   print(f" T{tier}: bow {b['maxHit']}/{b['accuracy']:.4f}/{b['dps']:.3f}/{b['ttkSeconds']:.1f}; staff {s['maxHit']}/{s['accuracy']:.4f}/{s['dps']:.3f}/{s['ttkSeconds']:.1f}; avg {x['avgdps']:.3f}; raw~{x['rawttk_approx']:.1f}; eatTTK {x['time_mean']:.1f} p90 {x['time_p90']:.1f}; dmg {x['dmg_mean']:.1f}; fish {x['fish_mean']:.1f} p90 {x['fish_p90']} p95 {x['fish_p95']}; P<=20 {x['p20']:.3f} <=23 {x['p23']:.3f}; incacc {x['accs']}")
 print()