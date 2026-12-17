#!/usr/bin/env python3
"""
Jeu de données de TEST pour une instance Dolibarr Kardinal, créé uniquement par l'API REST.

Crée :
  - un compte bancaire (pour les paiements) ;
  - des composants (matières), des produits finis et des services, et une nomenclature (BOM)
    par produit fini ;
  - N tiers (100 par défaut), dont exactement la moitié avec « Intra-réseau (sans redevance) » coché ;
  - pour chaque tiers, des affaires : devis (brouillon / ouvert / refusé / signé), commandes,
    factures, paiements et avoirs, répartis sur les 12 derniers mois.

Les documents sont créés étape par étape dans l'ordre chronologique, pour que la numérotation
(PR..., CO..., FA..., AV...) suive les dates.

Toutes les données créées sont marquées import_key = SEEDTEST (tiers, produits) pour pouvoir
les retrouver. À ne JAMAIS lancer sur une instance de production.

Usage :
  DOLAPIKEY=<jeton> python tools/seed_test_data.py [--url http://localhost:8095] [--tiers 100] [--seed 42]
"""
import argparse
import json
import os
import random
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

IMPORT_KEY = "SEEDTEST"
DAY = 86400


# --------------------------------------------------------------------------- API
class Api:
    def __init__(self, url, key):
        self.base = url.rstrip("/") + "/api/index.php"
        self.key = key
        self.calls = 0

    def req(self, method, path, data=None, params=None, ok404=False):
        url = self.base + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        body = json.dumps(data).encode() if data is not None else None
        r = urllib.request.Request(url, data=body, method=method, headers={
            "DOLAPIKEY": self.key, "Accept": "application/json", "Content-Type": "application/json"})
        self.calls += 1
        try:
            with urllib.request.urlopen(r, timeout=120) as resp:
                txt = resp.read().decode()
                return json.loads(txt) if txt else None
        except urllib.error.HTTPError as e:
            if ok404 and e.code == 404:
                return None
            raise RuntimeError(f"{method} {path} -> HTTP {e.code}: {e.read().decode()[:400]}")

    get = lambda s, p, **k: s.req("GET", p, **k)
    post = lambda s, p, d=None, **k: s.req("POST", p, d if d is not None else {}, **k)
    put = lambda s, p, d, **k: s.req("PUT", p, d, **k)


def ts(d):
    return int(d.timestamp())


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return "".join(c if c.isalnum() else "-" for c in s).strip("-").replace("--", "-")


# --------------------------------------------------------------------------- catalogue
# (ref, libellé, type 0=produit 1=service, prix de vente HT, prix de revient)
COMPONENTS = [
    ("CMP-DIBOND3", "Plaque Dibond 3 mm (m²)", 0, 0, 18.0),
    ("CMP-PVC5", "Plaque PVC expansé 5 mm (m²)", 0, 0, 9.5),
    ("CMP-PLEXI8", "Plaque plexiglas 8 mm (m²)", 0, 0, 42.0),
    ("CMP-VINYLE", "Adhésif vinyle coulé (m²)", 0, 0, 7.8),
    ("CMP-LAMINAT", "Lamination anti-UV (m²)", 0, 0, 4.2),
    ("CMP-LED", "Module LED 12V (unité)", 0, 0, 2.6),
    ("CMP-ALIM", "Alimentation LED 150W", 0, 0, 34.0),
    ("CMP-PROFALU", "Profilé aluminium caisson (ml)", 0, 0, 12.5),
    ("CMP-BACHE", "Bâche PVC 510 g (m²)", 0, 0, 5.4),
    ("CMP-OEILLET", "Œillets laiton (lot de 50)", 0, 0, 3.9),
    ("CMP-ENTRET", "Entretoises inox (lot de 4)", 0, 0, 6.5),
]
PRODUCTS = [
    ("ENS-CAISSON", "Enseigne caisson lumineux", 0, 1450.0, None),
    ("ENS-LETTRES", "Lettres découpées rétroéclairées", 0, 2350.0, None),
    ("PAN-DIBOND", "Panneau Dibond imprimé", 0, 185.0, None),
    ("PLQ-PRO", "Plaque professionnelle plexiglas", 0, 129.0, None),
    ("BAC-PUB", "Bâche publicitaire imprimée", 0, 165.0, None),
    ("VIT-ADH", "Vitrophanie adhésive", 0, 95.0, None),
    ("KAK-ROLL", "Kakémono roll-up 85x200", 0, 119.0, None),
    ("TOT-EXT", "Totem extérieur", 0, 3200.0, None),
    ("VEH-LETT", "Lettrage véhicule utilitaire", 0, 690.0, None),
]
SERVICES = [
    ("SRV-MAQ", "Création maquette graphique", 1, 75.0, None),
    ("SRV-POSE", "Pose sur site (heure)", 1, 65.0, None),
    ("SRV-DEPL", "Forfait déplacement", 1, 45.0, None),
    ("SRV-DEPOSE", "Dépose ancienne enseigne", 1, 220.0, None),
    ("SRV-ETUDE", "Étude technique et relevé de cotes", 1, 150.0, None),
]
# Nomenclatures : produit fini -> [(composant, quantité)]
BOMS = {
    "ENS-CAISSON": [("CMP-PROFALU", 6), ("CMP-PLEXI8", 1.5), ("CMP-LED", 40), ("CMP-ALIM", 1), ("CMP-VINYLE", 1.5)],
    "ENS-LETTRES": [("CMP-DIBOND3", 2), ("CMP-LED", 80), ("CMP-ALIM", 2), ("CMP-ENTRET", 6)],
    "PAN-DIBOND": [("CMP-DIBOND3", 1), ("CMP-VINYLE", 1), ("CMP-LAMINAT", 1)],
    "PLQ-PRO": [("CMP-PLEXI8", 0.2), ("CMP-VINYLE", 0.2), ("CMP-ENTRET", 1)],
    "BAC-PUB": [("CMP-BACHE", 3), ("CMP-OEILLET", 1)],
    "TOT-EXT": [("CMP-PROFALU", 10), ("CMP-DIBOND3", 4), ("CMP-LED", 60), ("CMP-ALIM", 1), ("CMP-VINYLE", 4)],
}

# --------------------------------------------------------------------------- tiers
ACTIVITIES = ["Boulangerie", "Garage", "Pharmacie", "Cabinet comptable", "Restaurant", "Agence immobilière",
              "Salon de coiffure", "Fleuriste", "Optique", "Auto-école", "Hôtel", "Boucherie", "Librairie",
              "Clinique vétérinaire", "Brasserie", "Menuiserie", "Plomberie", "Institut de beauté",
              "Pizzeria", "Cave à vins", "Crèche", "Pressing", "Bijouterie", "Fromagerie", "Électricité"]
NAMES = ["Martin", "Bernard", "Dubois", "Thomas", "Robert", "Richard", "Petit", "Durand", "Leroy", "Moreau",
         "Simon", "Laurent", "Lefèvre", "Michel", "Garcia", "David", "Bertrand", "Roux", "Vincent", "Fournier",
         "Morel", "Girard", "André", "Mercier", "Blanc", "Guérin", "Boyer", "Garnier", "Chevalier", "Rousseau"]
TOWNS = [("Orléans", "45000"), ("Olivet", "45160"), ("Tours", "37000"), ("Blois", "41000"),
         ("Chartres", "28000"), ("Montargis", "45200"), ("Bourges", "18000"), ("Vierzon", "18100"),
         ("Châteauroux", "36000"), ("Paris", "75011"), ("Lyon", "69003"), ("Nantes", "44000"),
         ("Bordeaux", "33000"), ("Lille", "59000"), ("Rennes", "35000"), ("Le Mans", "72000")]
STREETS = ["rue de la République", "avenue Jean Jaurès", "boulevard Victor Hugo", "rue du Général de Gaulle",
           "place du Martroi", "rue Nationale", "rue des Halles", "avenue de Paris", "rue Pasteur", "quai du Roi"]


def build_thirdparties(rnd, n):
    flags = [1] * (n // 2) + [0] * (n - n // 2)  # exactement 50 % intra réseaux
    rnd.shuffle(flags)
    used, out = set(), []
    for i in range(n):
        while True:
            name = f"{rnd.choice(ACTIVITIES)} {rnd.choice(NAMES)}"
            if name not in used:
                used.add(name)
                break
        town, zipc = rnd.choice(TOWNS)
        prospect = i % 7 == 6  # ~15 % de prospects (devis seulement)
        out.append({
            "name": name,
            "client": "2" if prospect else "1",
            "code_client": "auto",
            "address": f"{rnd.randint(1, 150)} {rnd.choice(STREETS)}",
            "zip": zipc, "town": town, "country_id": "1",
            "phone": f"0{rnd.choice('1234')} {rnd.randint(10, 99)} {rnd.randint(10, 99)} {rnd.randint(10, 99)} {rnd.randint(10, 99)}",
            "email": f"contact@{slug(name)}.example",
            "import_key": IMPORT_KEY,
            "note_private": "Donnée de test générée par tools/seed_test_data.py",
            "array_options": {"options_intra_reseau": str(flags[i])},
        })
    return out


# --------------------------------------------------------------------------- affaires
def build_deals(rnd, tiers, catalog, today):
    """Un scénario par affaire, avec toutes ses dates calculées à l'avance."""
    deals = []
    for t in tiers:
        nb = rnd.randint(1, 2) if t["client"] == "2" else rnd.randint(1, 3)
        for _ in range(nb):
            d0 = today - timedelta(days=rnd.randint(5, 360), hours=rnd.randint(0, 8))
            r = rnd.random()
            if t["client"] == "2":  # prospect : jamais de commande
                outcome = "draft" if r < .3 else "open" if r < .7 else "refused"
            else:
                outcome = "draft" if r < .1 else "open" if r < .22 else "refused" if r < .35 else "signed"
            lines = []
            for p in rnd.sample(catalog["sell"], rnd.randint(1, 4)):
                lines.append({"fk_product": p["id"], "product_type": p["type"], "qty": rnd.choice([1, 1, 1, 2, 3, 5]),
                              "subprice": p["price"], "tva_tx": 20, "remise_percent": rnd.choice([0, 0, 0, 5, 10])})
            deal = {"socid": t["id"], "lines": lines, "outcome": outcome, "d_propal": d0}
            if outcome == "signed":
                deal["d_order"] = min(d0 + timedelta(days=rnd.randint(2, 15)), today)
                if rnd.random() < .85:
                    deal["d_invoice"] = min(deal["d_order"] + timedelta(days=rnd.randint(3, 30)), today)
                    pay = rnd.random()
                    if pay < .65:
                        deal["d_payment"] = deal["d_invoice"] + timedelta(days=rnd.randint(0, 45))
                    elif pay < .75:
                        deal["d_payment"] = deal["d_invoice"] + timedelta(days=rnd.randint(0, 30))
                        deal["partial"] = True
                    if deal.get("d_payment") and deal["d_payment"] > today:
                        del deal["d_payment"]
                    if rnd.random() < .12:
                        deal["d_credit"] = min(deal["d_invoice"] + timedelta(days=rnd.randint(2, 25)), today)
                        deal["credit_full"] = rnd.random() < .4
            deals.append(deal)
    return deals


# --------------------------------------------------------------------------- étapes
def ensure_bank(api, today):
    accounts = api.get("/bankaccounts", ok404=True) or []
    for a in accounts:
        if a.get("ref") == "BQ-TEST":
            return int(a["id"])
    return int(api.post("/bankaccounts", {
        "ref": "BQ-TEST", "label": "Banque de test", "type": 1, "courant": 1, "clos": 0,
        "country_id": 1, "currency_code": "EUR", "date_solde": ts(today - timedelta(days=400)), "solde": 0}))


def ensure_products(api):
    catalog = {"by_ref": {}, "sell": []}
    for ref, label, ptype, price, cost in COMPONENTS + PRODUCTS + SERVICES:
        p = api.get(f"/products/ref/{urllib.parse.quote(ref)}", ok404=True)
        if p:
            pid = int(p["id"])
        else:
            data = {"ref": ref, "label": label, "type": ptype, "status": 1, "status_buy": 1,
                    "price": price, "price_base_type": "HT", "tva_tx": 20, "import_key": IMPORT_KEY}
            if cost:
                data["cost_price"] = cost
                data["status"] = 0  # composant : acheté, pas vendu
            pid = int(api.post("/products", data))
        item = {"id": pid, "ref": ref, "type": ptype, "price": price}
        catalog["by_ref"][ref] = item
        if not cost:
            catalog["sell"].append(item)
    return catalog


def ensure_boms(api, catalog):
    existing = api.get("/boms", ok404=True, params={"limit": 500}) or []
    have = {int(b["fk_product"]) for b in existing if b.get("fk_product")}
    created = 0
    for ref, comps in BOMS.items():
        prod = catalog["by_ref"][ref]
        if prod["id"] in have:
            continue
        # ref "(PROV)" : la vraie référence (BOMaamm-nnnn) est attribuée à la validation
        bid = int(api.post("/boms", {"ref": "(PROV)", "label": f"Nomenclature {ref}", "fk_product": prod["id"],
                                     "qty": 1, "bomtype": 0, "status": 0, "efficiency": 1}))
        for cref, qty in comps:
            api.post(f"/boms/{bid}/lines", {"fk_product": catalog["by_ref"][cref]["id"], "qty": qty, "efficiency": 1})
        api.post(f"/boms/{bid}/validate", {"notrigger": 0})
        created += 1
    return created


def progress(label, i, n):
    if i == n or i % 20 == 0:
        print(f"  {label} : {i}/{n}", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default=os.environ.get("DOLI_API_URL", "http://localhost:8095"))
    ap.add_argument("--tiers", type=int, default=100)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    key = os.environ.get("DOLAPIKEY")
    if not key:
        sys.exit("Définir la variable d'environnement DOLAPIKEY (jeton API Dolibarr).")

    api, rnd = Api(args.url, key), random.Random(args.seed)
    today = datetime.now().replace(minute=0, second=0, microsecond=0)
    t0 = time.time()
    stats = {}

    print("1. Compte bancaire, produits, services, composants, nomenclatures")
    bank = ensure_bank(api, today)
    catalog = ensure_products(api)
    stats["nomenclatures"] = ensure_boms(api, catalog)
    stats["produits/services/composants"] = len(catalog["by_ref"])
    modes = {p["code"]: int(p["id"]) for p in api.get("/setup/dictionary/payment_types", params={"limit": 50})}
    pay_modes = [modes[c] for c in ("VIR", "CHQ", "CB") if c in modes]

    print(f"2. Tiers ({args.tiers})")
    tiers = build_thirdparties(rnd, args.tiers)
    for i, t in enumerate(tiers, 1):
        t["id"] = int(api.post("/thirdparties", t))
        progress("tiers", i, len(tiers))
    stats["tiers"] = len(tiers)
    stats["dont intra réseau"] = sum(t["array_options"]["options_intra_reseau"] == "1" for t in tiers)

    deals = build_deals(rnd, tiers, catalog, today)

    print(f"3. Devis ({len(deals)})")
    for i, d in enumerate(sorted(deals, key=lambda x: x["d_propal"]), 1):
        d["propal"] = int(api.post("/proposals", {"socid": d["socid"], "date": ts(d["d_propal"]),
                                                   "duree_validite": 30, "lines": d["lines"]}))
        if d["outcome"] != "draft":
            api.post(f"/proposals/{d['propal']}/validate", {"notrigger": 0})
        if d["outcome"] in ("signed", "refused"):
            api.post(f"/proposals/{d['propal']}/close", {"status": 2 if d["outcome"] == "signed" else 3,
                                                         "note_private": "", "notrigger": 0})
        progress("devis", i, len(deals))
    stats["devis"] = len(deals)

    orders = sorted([d for d in deals if "d_order" in d], key=lambda x: x["d_order"])
    print(f"4. Commandes ({len(orders)})")
    for i, d in enumerate(orders, 1):
        o = api.post(f"/orders/createfromproposal/{d['propal']}")
        d["order"] = int(o["id"])
        api.put(f"/orders/{d['order']}", {"date": ts(d["d_order"]), "date_commande": ts(d["d_order"])})
        api.post(f"/orders/{d['order']}/validate", {"idwarehouse": 0, "notrigger": 0})
        progress("commandes", i, len(orders))
    stats["commandes"] = len(orders)

    invoices = sorted([d for d in deals if "d_invoice" in d], key=lambda x: x["d_invoice"])
    print(f"5. Factures ({len(invoices)})")
    for i, d in enumerate(invoices, 1):
        inv = api.post(f"/invoices/createfromorder/{d['order']}")
        d["invoice"] = int(inv["id"])
        api.put(f"/invoices/{d['invoice']}", {"date": ts(d["d_invoice"]), "date_lim_reglement": ts(d["d_invoice"] + timedelta(days=30))})
        api.post(f"/invoices/{d['invoice']}/validate", {"idwarehouse": 0, "notrigger": 0})
        api.post(f"/orders/{d['order']}/setinvoiced")
        d["total_ttc"] = float(api.get(f"/invoices/{d['invoice']}")["total_ttc"])
        progress("factures", i, len(invoices))
    stats["factures"] = len(invoices)

    credits = sorted([d for d in invoices if "d_credit" in d], key=lambda x: x["d_credit"])
    print(f"6. Avoirs ({len(credits)})")
    for i, d in enumerate(credits, 1):
        src = api.get(f"/invoices/{d['invoice']}")
        if d["credit_full"]:
            lines = [{"fk_product": l["fk_product"], "product_type": l["product_type"], "qty": l["qty"],
                      "subprice": abs(float(l["subprice"])), "tva_tx": l["tva_tx"], "remise_percent": l["remise_percent"]}
                     for l in src["lines"]]
        else:  # geste commercial : 10 % du HT de la facture
            lines = [{"desc": "Geste commercial", "product_type": 1, "qty": 1, "tva_tx": 20,
                      "subprice": round(float(src["total_ht"]) * .10, 2)}]
        cid = int(api.post("/invoices", {"socid": d["socid"], "type": 2, "fk_facture_source": d["invoice"],
                                         "date": ts(d["d_credit"]), "lines": lines}))
        api.post(f"/invoices/{cid}/validate", {"idwarehouse": 0, "notrigger": 0})
        total = float(api.get(f"/invoices/{cid}")["total_ttc"])
        if total >= 0:
            raise RuntimeError(f"Avoir {cid} : total {total} attendu négatif")
        d["credit"], d["credit_ttc"] = cid, total
        progress("avoirs", i, len(credits))
    stats["avoirs"] = len(credits)

    payments = sorted([d for d in invoices if "d_payment" in d], key=lambda x: x["d_payment"])
    print(f"7. Paiements ({len(payments)})")
    names = {t["id"]: t["name"] for t in tiers}
    paid = 0
    for i, d in enumerate(payments, 1):
        if d.get("credit"):  # l'avoir est d'abord imputé sur la facture : il réduit le reste à payer
            api.post(f"/invoices/{d['credit']}/markAsCreditAvailable")
            disc = api.get(f"/invoices/{d['credit']}/discount")
            api.post(f"/invoices/{d['invoice']}/usecreditnote/{disc['id']}")
        due = round(d["total_ttc"] + d.get("credit_ttc", 0), 2)
        if due > 0:
            amount = round(due * rnd.choice([.3, .5]), 2) if d.get("partial") else due
            mode = rnd.choice(pay_modes)
            api.post("/invoices/paymentsdistributed", {
                "arrayofamounts": {str(d["invoice"]): {"amount": f"{amount:.2f}", "multicurrency_amount": ""}},
                "datepaye": ts(d["d_payment"]), "paymentid": mode, "accountid": bank,
                "closepaidinvoices": "no" if d.get("partial") else "yes",
                "comment": "Paiement de test", "chqemetteur": names[d["socid"]] if mode == modes.get("CHQ") else ""})
            paid += 1
        progress("paiements", i, len(payments))
    stats["paiements"] = paid
    stats["dont paiements partiels"] = sum(1 for d in payments if d.get("partial"))

    print(f"\nTerminé en {time.time() - t0:.0f} s ({api.calls} appels API)")
    for k, v in stats.items():
        print(f"  {k:30} {v}")


if __name__ == "__main__":
    main()
