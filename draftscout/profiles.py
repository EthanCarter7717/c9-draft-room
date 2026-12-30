"""Curated champion draft-profile tags for team-composition breakdowns.

These tags are a hand-written, qualitative classification of each champion's typical damage type,
power curve and draft traits, as commonly discussed by coaches and analysts. They are NOT derived
from the match dataset and carry no statistics; every count shown in the UI is simply the number of
picked champions carrying a tag. Unknown champions are reported as "unclassified" rather than guessed.

damage: "AD" (mostly physical), "AP" (mostly magic), "MIX" (hybrid or true damage / flexible builds)
curve:  "early", "mid" or "late" (where the champion is typically strongest)
traits: any of engage, pick, poke, peel, siege, splitpush, frontline, scaling, global
"""
from __future__ import annotations

PROFILES: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "Aatrox": ("AD", "mid", ("frontline",)),
    "Ahri": ("AP", "mid", ("pick",)),
    "Akali": ("AP", "mid", ("pick",)),
    "Akshan": ("AD", "mid", ("pick",)),
    "Alistar": ("AP", "early", ("engage", "peel", "frontline")),
    "Ambessa": ("AD", "mid", ("frontline",)),
    "Amumu": ("AP", "mid", ("engage", "frontline")),
    "Anivia": ("AP", "late", ("peel", "scaling")),
    "Annie": ("AP", "mid", ("engage", "pick")),
    "Aphelios": ("AD", "late", ("scaling",)),
    "Ashe": ("AD", "mid", ("engage", "pick", "poke")),
    "Aurelion Sol": ("AP", "late", ("scaling",)),
    "Aurora": ("AP", "mid", ()),
    "Azir": ("AP", "late", ("scaling", "poke")),
    "Bard": ("AP", "mid", ("pick", "peel")),
    "Bel'Veth": ("AD", "late", ("scaling",)),
    "Blitzcrank": ("AP", "early", ("pick", "engage")),
    "Brand": ("AP", "mid", ("poke",)),
    "Braum": ("AP", "mid", ("peel", "engage", "frontline")),
    "Briar": ("AD", "mid", ()),
    "Caitlyn": ("AD", "early", ("siege", "poke")),
    "Camille": ("AD", "mid", ("splitpush", "pick")),
    "Cassiopeia": ("AP", "late", ("scaling",)),
    "Cho'Gath": ("AP", "mid", ("frontline",)),
    "Corki": ("MIX", "mid", ("poke",)),
    "Darius": ("AD", "early", ("frontline",)),
    "Diana": ("AP", "mid", ("engage",)),
    "Dr. Mundo": ("AD", "late", ("frontline", "scaling")),
    "Draven": ("AD", "early", ()),
    "Ekko": ("AP", "mid", ("pick",)),
    "Elise": ("AP", "early", ("pick",)),
    "Evelynn": ("AP", "mid", ("pick",)),
    "Ezreal": ("AD", "mid", ("poke",)),
    "Fiddlesticks": ("AP", "mid", ("engage",)),
    "Fiora": ("AD", "late", ("splitpush", "scaling")),
    "Fizz": ("AP", "mid", ("pick",)),
    "Galio": ("AP", "mid", ("engage", "global", "frontline")),
    "Gangplank": ("AD", "late", ("global", "scaling")),
    "Garen": ("AD", "mid", ("frontline",)),
    "Gnar": ("AD", "mid", ("engage", "frontline")),
    "Gragas": ("AP", "mid", ("engage", "frontline")),
    "Graves": ("AD", "mid", ()),
    "Gwen": ("AP", "late", ("splitpush", "scaling")),
    "Hecarim": ("AD", "mid", ("engage",)),
    "Heimerdinger": ("AP", "mid", ("siege", "poke")),
    "Hwei": ("AP", "mid", ("poke",)),
    "Illaoi": ("AD", "mid", ()),
    "Irelia": ("AD", "mid", ()),
    "Ivern": ("AP", "mid", ("peel",)),
    "Janna": ("AP", "mid", ("peel",)),
    "Jarvan IV": ("AD", "early", ("engage", "frontline")),
    "Jax": ("AD", "late", ("splitpush", "scaling")),
    "Jayce": ("AD", "early", ("poke",)),
    "Jhin": ("AD", "mid", ("pick",)),
    "Jinx": ("AD", "late", ("scaling",)),
    "K'Sante": ("AD", "mid", ("frontline", "engage")),
    "Kai'Sa": ("MIX", "late", ("scaling",)),
    "Kalista": ("AD", "early", ()),
    "Karma": ("AP", "early", ("poke", "peel")),
    "Karthus": ("AP", "late", ("global", "scaling")),
    "Kassadin": ("AP", "late", ("scaling",)),
    "Katarina": ("AP", "mid", ()),
    "Kayle": ("MIX", "late", ("scaling",)),
    "Kayn": ("AD", "mid", ()),
    "Kennen": ("AP", "mid", ("engage",)),
    "Kha'Zix": ("AD", "mid", ("pick",)),
    "Kindred": ("AD", "mid", ()),
    "Kled": ("AD", "early", ("engage",)),
    "Kog'Maw": ("MIX", "late", ("scaling",)),
    "LeBlanc": ("AP", "early", ("pick",)),
    "Lee Sin": ("AD", "early", ("pick",)),
    "Leona": ("AP", "early", ("engage", "frontline")),
    "Locke": ("AP", "mid", ("pick",)),
    "Lillia": ("AP", "mid", ()),
    "Lissandra": ("AP", "mid", ("engage", "pick")),
    "Lucian": ("AD", "early", ()),
    "Lulu": ("AP", "mid", ("peel",)),
    "Lux": ("AP", "mid", ("poke", "pick")),
    "Malphite": ("AP", "mid", ("engage", "frontline")),
    "Malzahar": ("AP", "mid", ("pick",)),
    "Maokai": ("AP", "mid", ("engage", "frontline", "peel")),
    "Master Yi": ("AD", "late", ("scaling",)),
    "Mel": ("AP", "mid", ("poke",)),
    "Milio": ("AP", "mid", ("peel",)),
    "Miss Fortune": ("AD", "mid", ("poke",)),
    "Mordekaiser": ("AP", "mid", ("frontline",)),
    "Morgana": ("AP", "mid", ("pick", "peel")),
    "Naafiri": ("AD", "mid", ("pick",)),
    "Nami": ("AP", "mid", ("peel", "engage")),
    "Nasus": ("AD", "late", ("scaling", "splitpush")),
    "Nautilus": ("AP", "early", ("engage", "frontline")),
    "Neeko": ("AP", "mid", ("engage",)),
    "Nidalee": ("AP", "early", ("poke",)),
    "Nilah": ("AD", "late", ("scaling",)),
    "Nocturne": ("AD", "mid", ("engage", "global", "pick")),
    "Nunu & Willump": ("AP", "early", ("engage", "frontline")),
    "Olaf": ("AD", "early", ()),
    "Orianna": ("AP", "mid", ("engage", "poke")),
    "Ornn": ("AD", "late", ("engage", "frontline", "scaling")),
    "Pantheon": ("AD", "early", ("engage", "global")),
    "Poppy": ("AD", "mid", ("frontline", "peel")),
    "Pyke": ("AD", "early", ("pick",)),
    "Qiyana": ("AD", "mid", ("engage", "pick")),
    "Quinn": ("AD", "early", ()),
    "Rakan": ("AP", "mid", ("engage", "peel")),
    "Rammus": ("AP", "mid", ("engage", "frontline")),
    "Rek'Sai": ("AD", "early", ("engage",)),
    "Rell": ("AP", "mid", ("engage", "frontline")),
    "Renata Glasc": ("AP", "mid", ("peel",)),
    "Renekton": ("AD", "early", ("frontline",)),
    "Rengar": ("AD", "mid", ("pick",)),
    "Riven": ("AD", "mid", ()),
    "Rumble": ("AP", "mid", ()),
    "Ryze": ("AP", "late", ("scaling",)),
    "Samira": ("AD", "mid", ()),
    "Sejuani": ("AP", "mid", ("engage", "frontline")),
    "Senna": ("AD", "late", ("scaling", "poke")),
    "Seraphine": ("AP", "late", ("peel", "poke", "scaling")),
    "Sett": ("AD", "mid", ("frontline", "engage")),
    "Shaco": ("AD", "early", ("pick",)),
    "Shen": ("AD", "mid", ("global", "frontline", "peel")),
    "Shyvana": ("MIX", "mid", ()),
    "Singed": ("AP", "mid", ("splitpush",)),
    "Sion": ("AD", "mid", ("frontline", "engage")),
    "Sivir": ("AD", "late", ("scaling",)),
    "Skarner": ("AD", "mid", ("engage", "pick", "frontline")),
    "Smolder": ("MIX", "late", ("scaling",)),
    "Sona": ("AP", "late", ("peel", "scaling")),
    "Soraka": ("AP", "mid", ("peel",)),
    "Swain": ("AP", "mid", ("frontline",)),
    "Sylas": ("AP", "mid", ()),
    "Syndra": ("AP", "mid", ("pick",)),
    "Tahm Kench": ("AP", "mid", ("peel", "frontline")),
    "Taliyah": ("AP", "mid", ("pick",)),
    "Talon": ("AD", "early", ("pick",)),
    "Taric": ("AP", "mid", ("peel", "engage")),
    "Teemo": ("AP", "mid", ("splitpush",)),
    "Thresh": ("AP", "mid", ("pick", "peel", "engage")),
    "Tristana": ("AD", "mid", ("siege",)),
    "Trundle": ("AD", "mid", ("splitpush", "frontline")),
    "Tryndamere": ("AD", "late", ("splitpush", "scaling")),
    "Twisted Fate": ("AP", "mid", ("global", "pick")),
    "Twitch": ("AD", "late", ("scaling",)),
    "Udyr": ("AD", "mid", ("frontline",)),
    "Urgot": ("AD", "mid", ("frontline",)),
    "Varus": ("AD", "mid", ("poke", "pick")),
    "Vayne": ("AD", "late", ("scaling",)),
    "Veigar": ("AP", "late", ("pick", "scaling")),
    "Vel'Koz": ("AP", "mid", ("poke",)),
    "Vex": ("AP", "mid", ("engage",)),
    "Vi": ("AD", "mid", ("engage", "pick")),
    "Viego": ("AD", "mid", ()),
    "Viktor": ("AP", "late", ("scaling", "poke")),
    "Vladimir": ("AP", "late", ("scaling",)),
    "Volibear": ("AD", "early", ("engage", "frontline")),
    "Warwick": ("AD", "early", ()),
    "Wukong": ("AD", "mid", ("engage",)),
    "Xayah": ("AD", "late", ("scaling",)),
    "Xerath": ("AP", "mid", ("poke", "siege")),
    "Xin Zhao": ("AD", "early", ("engage",)),
    "Yasuo": ("AD", "late", ("scaling",)),
    "Yone": ("AD", "late", ("scaling",)),
    "Yorick": ("AD", "late", ("splitpush",)),
    "Yunara": ("AD", "late", ("scaling",)),
    "Zaahen": ("AD", "mid", ("frontline",)),
    "Yuumi": ("AP", "late", ("peel",)),
    "Zac": ("AP", "mid", ("engage", "frontline")),
    "Zed": ("AD", "mid", ("pick",)),
    "Zeri": ("AD", "late", ("scaling",)),
    "Ziggs": ("AP", "mid", ("siege", "poke")),
    "Zilean": ("AP", "late", ("peel",)),
    "Zoe": ("AP", "mid", ("pick", "poke")),
    "Zyra": ("AP", "mid", ("poke",)),
}

TRAITS = ["engage", "pick", "poke", "peel", "siege", "splitpush", "frontline", "scaling", "global"]


def profile(champ: str) -> dict | None:
    p = PROFILES.get(champ)
    if not p:
        return None
    return {"damage": p[0], "curve": p[1], "traits": list(p[2])}


def composition(picks: list[str]) -> dict:
    """Aggregate curated tags over one side's picks."""
    damage = {"AD": 0, "AP": 0, "MIX": 0}
    curve = {"early": 0, "mid": 0, "late": 0}
    traits = {t: 0 for t in TRAITS}
    unknown = []
    rows = []
    for c in picks:
        p = profile(c)
        if p is None:
            unknown.append(c)
            rows.append({"champion": c, "damage": None, "curve": None, "traits": []})
            continue
        damage[p["damage"]] += 1
        curve[p["curve"]] += 1
        for t in p["traits"]:
            traits[t] += 1
        rows.append({"champion": c, **p})
    notes = []
    known = sum(damage.values())
    if known >= 3:
        if damage["AP"] == 0 and damage["MIX"] == 0:
            notes.append("All physical damage so far: opponents can itemise armour.")
        if damage["AD"] == 0 and damage["MIX"] == 0:
            notes.append("All magic damage so far: opponents can itemise magic resistance.")
        if traits["engage"] == 0 and traits["pick"] == 0 and len(picks) >= 4:
            notes.append("No engage or pick tools tagged yet: starting fights may be hard.")
        if traits["frontline"] == 0 and len(picks) >= 4:
            notes.append("No frontline tagged yet: the back line may be exposed.")
    return {"damage": damage, "curve": curve, "traits": traits, "unclassified": unknown,
            "champions": rows, "notes": notes}
