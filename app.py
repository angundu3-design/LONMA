from flask import Flask,request,jsonify,render_template_string,redirect,send_file,session,Response
import sqlite3,os,secrets,io,re,csv
from werkzeug.security import generate_password_hash,check_password_hash
app=Flask(__name__);DB="lonma.db"
MONTHLY_RATE = 300
END_YR = 250000  # 250000 to share + 250000 retained = 250000 fund
# SINGLE SOURCE - Overview + Shareout both use this
def load_seed(force=False):
    c = get_db()
    try:
        lines = SEED_TXT.strip().splitlines()
        print(f"SEED_TXT has {len(lines)} lines, first: {lines[0] if lines else 'EMPTY'}")
        n = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        print(f"DB already has {n} users")
        if n > 0 and not force:
            return 0
        if force:
            c.execute("DELETE FROM users")
        count = 0
        last_err = ""
        for line in lines[1:]:
           parts = line.strip().split("\t")
if len(parts) < 4:
    continue
try:
    months = int(parts[-1])
    phone = parts[-2].strip()
    name = parts[0].strip()
    project = parts[1].strip()
                project = " ".join(parts[2:-2]) or "LONMA"
                jm = 13 - months
                mj = f"2026-{jm:02d}"
                c.execute("INSERT INTO users (staff_no, full_names, project, email, month_joined) VALUES (?,?,?,?,?)", (phone[-4:], name, project, "", mj))
                count += 1
            except Exception as e:
                last_err = str(e)
                print(f"INSERT FAIL: {e} | line: {line}")
                continue
        c.commit()
        print(f"INSERTED {count}, last_err={last_err}")
        return count
    finally:
        c.close()

@app.route("/seed-now")
def seed_now():
    n = load_seed(force=True)
    return f"SEEDED {n} members - SEED_TXT lines: {len(SEED_TXT.strip().splitlines())} - go to /shareout"

def get_shared_data():
    members = get_members()
    total_members = len(members)
    total_months = sum(m.get("months", 0) for m in members)
    BF = 250000  # 250000 to share + 250000 retained
    retained = 250000
    to_share = BF - retained  # 250000
    rate = to_share / total_months if total_months else 0
    return {
        "members": members,
        "total_members": total_members,
        "total_months": total_months,
        "BF": BF,
        "retained": retained,
        "to_share": to_share,
        "rate": rate
    }
MONTHS = {"jan":1,"feb":2,"mar":3,"marh":3,"apr":4,"may":5,"jun":6,
          "jul":7,"aug":8,"sep":9,"sept":9,"oct":10,"nov":11,"dec":12}

def parse_join(s):
    low = str(s).lower().strip()
    year = None
    for y in range(2005, 2027):
        if str(y) in low:
            year = y
    if year is None:
        if "-26" in low or "_26" in low:
            year = 2026
        elif "-25" in low or "_25" in low:
            year = 2025
        else:
            return None, None
    month = 1
    norm = low.replace(".", "/").replace("-", "/").replace(",", "/").replace(" ", "/")
    parts = [p for p in norm.split("/") if p != ""]
    if len(parts) >= 3 and parts[0].strip().isdigit() and parts[1].strip().isdigit():
        try:
            m = int(parts[1].strip())
            if 1 <= m <= 12:
                return year, m
        except:
            pass
    for k, v in MONTHS.items():
        if k in low:
            month = v
            break
    return year, month

def eff_months(join_txt):
    year, month = parse_join(join_txt)
    if year is None:
        return 12
    if year <= 2025:
        return 12  # COMBINED - 2025 and below = same
    if year == 2026:
        return 13 - month  # Jan=12 ... Sep=4 ... Nov=2
    return 0

MONTH_NAMES = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
               "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

def fmt_join(join_txt):
    year, month = parse_join(join_txt)
    if year is None:
        return str(join_txt)
    if year == 2026:
        return f"{MONTH_NAMES[month]} 2026"
    return str(join_txt)
# --- Mpesa numbers from mpesa.txt ---
MPESA_BY_STAFF = {}
MPESA_BY_NAME = {}
MPESA_BY_STAFF = {}
MPESA_BY_STAFF_NAME = {}
try:
    import re
    with open("mpesa.txt", encoding="utf-8", errors="ignore") as _f:
        for _line in _f:
            _line = _line.strip()
            if not _line or _line.lower().startswith("staff"):
                continue
            _m = re.search(r"(254\d{9}|0\d{9}|\+254\d{9})", _line)
            if not _m:
                continue
            _num = _m.group(1)
            _before = _line[:_m.start()].strip()
            _toks = _before.split()
            if _toks and _toks[0].isdigit():
                _staff = _toks[0]
                _name = " ".join(_toks[1:])
            else:
                _staff = ""
                _name = _before
            _nkey = " ".join(_name.lower().split())
            if _nkey:
                MPESA_BY_NAME[_nkey] = _num
                MPESA_BY_STAFF_NAME[_nkey] = _num
            if _staff:
                MPESA_BY_STAFF[_staff] = _num
                MPESA_BY_STAFF_NAME[_staff] = _num
                MPESA_BY_STAFF_NAME[_staff + "|" + _nkey] = _num
except Exception:
    pass
    pass
def months_in_period(join_date):
    # PERIOD Dec 2025 - Nov 2026
    # 2025 and below = 12, 2026 = 11 - month (Jan=11, Feb=10 ... Sep=3, Nov=1, Dec=0)
    year, month = parse_join(join_date)
    if year is None:
        return 12
    if year <= 2025:
        return 12
    if year == 2026:
         return 11 - month
    return 0
def member_month_flags(join_date):
    months = months_in_period(join_date)
    start = 13 - months
    if months == 12:
        start = 1
    if months == 0:
        start = 99
    return [1 if (i + 1) >= start else 0 for i in range(12)]

BENEFICIARIES_TRANSACTIONS = 1400
FARES_TOTAL = 33500
FARES_TRANSACTIONS = 2400
DISTRIBUTABLE = 250000
PROJECTS = ["Antonia","GCB-MT","GCB-TDs","Higchem","HQ","Java House","Kanji","Pwani Oil Products","SC Johnson","TF-WS","TF-LM","TF-MT"]
PROJECTS_DATA = [
    {"name": "Pwani", "values": [21000, 20400, 21300, 21000, 21300, 21600, 21300, 21600, 20700, 15300, 14700, 14700]},
    {"name": "Java House", "values": [9000, 9600, 9900, 9900, 9600, 9300, 9600, 9300, 9900, 9900, 10200, 10200]},
    {"name": "SC Johnson", "values": [10500, 9600, 10200, 9900, 9900, 9300, 9400, 8700, 8100, 8100, 8100, 8100]},
    {"name": "Kanji", "values": [900, 900, 900, 900, 900, 900, 900, 900, 900, 900, 900, 900]},
    {"name": "HQ", "values": [1200, 1200, 1200, 1200, 1200, 1200, 1200, 1200, 1500, 1500, 1500, 1500]},
    {"name": "Gcb - MT", "values": [4500, 4500, 4800, 4800, 4800, 4500, 6000, 5100, 6000, 5700, 6000, 6000]},
    {"name": "TF-WS", "values": [4800, 5100, 4800, 4800, 4800, 4500, 4500, 4200, 3900, 3900, 3900, 3900]},
    {"name": "TF-LM", "values": [12300, 12300, 11700, 11700, 12600, 9300, 9900, 9900, 10200, 12000, 11400, 11400]},
    {"name": "TF - MT", "values": [19800, 20700, 21900, 22200, 21300, 21300, 21300, 21300, 22200, 21900, 21300, 21300]},
    {"name": "Gcb-TDs", "values": [2700, 3000, 3000, 3300, 3600, 3600, 3600, 3600, 4800, 5100, 4800, 4800]},
    {"name": "Higchem", "values": [0, 0, 0, 0, 0, 4800, 5100, 5100, 5400, 4800, 4800, 4800]},
    {"name": "Antonia", "values": [0, 0, 0, 0, 0, 900, 900, 600, 600, 600, 600]},
]
MONTHS = ["DEC", "JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV"]
MONTH_TOTALS = [86700, 87300, 89700, 89700, 90000, 90300, 92400, 92400, 94800, 89700, 87900, 87900]
BENEFICIARIES = [
    {"name": "ROSE Lumonya SAIDI", "project": "POPL", "reason": "Death-Father", "date": "Dec-25", "amount": 40000},
    {"name": "Nostar", "project": "TF", "reason": "Loss of earning", "date": "Dec-25", "amount": 19000},
    {"name": "SUSAN NDUNGU", "project": "TF", "reason": "Death-Father", "date": "Jan-26", "amount": 40000},
    {"name": "Irene Wairimu", "project": "Java", "reason": "Death-Guardian", "date": "May-26", "amount": 40000},
    {"name": "Mercy Mwende", "project": "GCB", "reason": "Loss of earning", "date": "May-26", "amount": 11075},
    {"name": "Damarais Muyoka", "project": "TF", "reason": "Death-Father", "date": "May-26", "amount": 40000},
    {"name": "Ruth Amollo Nyangun", "project": "", "reason": "Death-Father", "date": "Jun-26", "amount": 40000},
    {"name": "Sheila Okomo", "project": "TF", "reason": "Loss of earning", "date": "May", "amount": 9000},
    {"name": "Sheila Okomo", "project": "TF", "reason": "Loss of earning", "date": "June", "amount": 9000},
    {"name": "—", "project": "TF", "reason": "Death-Father", "date": "", "amount": 40000},
    {"name": "Vivian Moraa", "project": "Java", "reason": "Loss of earning", "date": "", "amount": 11000},
    {"name": "Hannah Wanjiku", "project": "TF", "reason": "Death-Father", "date": "17th Aug", "amount": 40000},
    {"name": "Sherine Atieno Otieno", "project": "Antonia", "reason": "Mother-Death", "date": "Nov. 2026", "amount": 40000},
    {"name": "Brenda Achieng", "project": "TF", "reason": "Mother-Death", "date": "Nov. 2026", "amount": 40000},
]
def get_stats():
    return {
        "bf": BF,
        "reserve": RESERVE,
        "end_yr": END_YR,
        "to_share": TO_SHARE,
        "grand_total": GRAND_TOTAL,
        "expenditures": EXPENDITURES,
        "beneficiaries_total": BENEFICIARIES_TOTAL,
        "beneficiaries_transactions": BENEFICIARIES_TRANSACTIONS,
        "fares_total": FARES_TOTAL,
        "fares_transactions": FARES_TRANSACTIONS,
        "projects": PROJECTS_DATA,
        "months": MONTHS,
        "month_totals": MONTH_TOTALS,
        "beneficiaries": BENEFICIARIES,
        "period_label": PERIOD_LABEL,
        "period_start": PERIOD_START,
        "period_end": PERIOD_END,
    }
PWANI_LOGO="https://africasustainabilitymatters.com/wp-content/uploads/2020/03/Pwani-logo-585x390.png"
JAVA_LOGO="https://files.startupranking.com/startup/thumb/63544_1f9d3a70b8f51acd40ff73fd3e16bdefdfa00adc_java-house_l.jpg"
SCJ_LOGO="https://bhp-plus.pl/usr/s.c.-johnson-logo.png"
HIGHCHEM_LOGO="https://directory.africa-business.com/assets/uploads/logo/highchemafrica1.png"
PMAP={"Antonio":"Antonia","ANTONIA":"Antonia","Antonia":"Antonia","GCB-MT":"GCB-MT","GCB MT":"GCB-MT","GCB":"GCB-MT","GCB-Ws":"GCB-TDs","GCB Ws":"GCB-TDs","GCB TDS":"GCB-TDs","GCB-TDs":"GCB-TDs","GCB-TDS":"GCB-TDs","Higchem":"Higchem","HIGHCHEM":"Higchem","HIGCHEM MARKETING LIMITED":"Higchem","Hichem":"Higchem","Highchem":"Higchem","HQ":"HQ","Kanji":"Kanji","KHS":"Kanji","Kaysalt":"Kanji","Kenafric":"Kanji","LAB":"Kanji","Java House":"Java House","JAVA":"Java House","Java":"Java House","Pwani Oil Products":"Pwani Oil Products","PWANI":"Pwani Oil Products","Pwani":"Pwani Oil Products","pwani":"Pwani Oil Products","Pwani Oil Products Ltd.":"Pwani Oil Products","SC Johnson":"SC Johnson","SJ Johnson":"SC Johnson","JOHNSON":"SC Johnson","Johnson":"SC Johnson","SJ":"SC Johnson","SCJohnson":"SC Johnson","Scjohnsons":"SC Johnson","scjohnsons":"SC Johnson","TF WSL":"TF WSL","TF WS":"TF WSL","TF-WS":"TF WSL","TF":"TF WSL","TF-LM":"TF-LM","TF LM":"TF-LM","TF-MT":"TF-MT","TF MT":"TF-MT"}
def norm_project(p):
 p=(p or "").strip()
 if p in PMAP: return PMAP[p]
 up=" ".join(p.upper().split())
 if up in PMAP: return PMAP[up]
  
 return PMAP.get(p.title(),p or "Pwani Oil Products")
ADMIN_KEY = os.environ.get("ADMIN_KEY", "lonma_api_key_12345").strip()
ADMIN_EMAIL = "marlonkikuyu@gmail.com"
ADMIN_PASS = os.environ.get("ADMIN_PASS", "admin123")

def is_admin():
    return session.get("user_email", "").lower() == ADMIN_EMAIL
RESERVE_AMOUNT = 250000

def get_distributable(total_balance):
    distributable = total_balance - RESERVE_AMOUNT
    return max(distributable, 0)

# BF & END YR Update
BF = 250000
RESERVE = RESERVE_AMOUNT
END_YR = BF - RESERVE
TO_SHARE = END_YR
PERIOD_START = (2025, 1)
PERIOD_END = (2025, 12)
MONTHLY_RATE = 300
END_YR = BF - RESERVE  # 250000 - to share
SEED_TXT = """Member Project M-PESA Months
ALEX MUKUNZA ODERA\tGCB-TDs\t254717436426\t12
ANN NJERI KAREIYA\tTF-WSL\t254797359232\t12
ANNFRIDAH MAKENA\tGCB-TDs\t254721161520\t12
Afline Anyango Onyango\tSC Johnson\t254740534539\t12
Agnes Wangu Mwangi\tSC Johnson\t254721967543\t12
Alex Shangala\tPwani Oil Products\t254717456707\t12
Alice Maina\tJava House\t254725204906\t6
Anastacia Mwende Mutua\tTF-MT\t254790681159\t11
Angela Nyaguthii Gathege\tPwani Oil Products\t254726430593\t12
Ann Njoroge\tTF-MT\t254796139600\t9
Anna Mbinya Kalia\tHigchem\t254746423384\t5
Anne Kamonya Mulema\tJava House\t254729218786\t12
Anthony Manyara Chania\tPwani Oil Products\t254718132223\t12
BENTA ACHIENG MURUKA\tPwani Oil Products\t254790562926\t12
BRENDA NELIMA WAFULA\tPwani Oil Products\t254746780659\t12
Bartholomew Wea musundi\tTF-MT\t254113993815\t1
Belinda chemtai\tPwani Oil Products\t254797859787\t8
Benjamin Odiwuor Mboya\tPwani Oil Products\t254707452463\t12
Beryl Jeptoo\tTF-MT\t254798712143\t5
Betty Akinyi Namamba\tPwani Oil Products\t254742165276\t12
Bonface Nzuki\tSC Johnson\t254757137193\t10
Brenda joy nyongesa\tTF-MT\t254740789401\t12
Brendah Achieng Gumba\tTF-MT\t254715838820\t12
Brian Kang'ethe\tTF-MT\t254758585190\t6
Brian Mwenda Njue\tJava House\t254768123641\t12
Brian Ombwori Osese\tTF-MT\t254724708419\t12
Bryton Otieno okoth\tTF-MT\t254719313834\t4
CATHERINE MUKAMI\tTF-WSL\t254717410575\t11
CELESTINE ACHIENG\tGCB-TDs\t254745890917\t12
CELESTINE ATIENO SADAKA\tHQ\t254723233269\t12
Caren Nanjala Chonge\tPwani Oil Products\t254119400277\t12
Caroline Kathomi Njebiu\tSC Johnson\t254724304441\t12
Caroline Maina\tGCB-MT\t254797764532\t5
Caroline Muthoni Mugo\tJava House\t254710680618\t12
Catherine Awino Agutu\tTF-MT\t254743808709\t12
Celestine Auma Ouko\tSC Johnson\t254725543224\t12
Celine Nasimiyu Wamalwa\tPwani Oil Products\t254724039799\t12
Charity Moraa Juma\tJava House\t254742731656\t5
Charles Adika\tPwani Oil Products\t254700771167\t12
Charles kimutai Kirui\tPwani Oil Products\t254721435024\t12
Christine Wangu namange\tTF-MT\t254713443611\t10
Clarice achieng omayw\tKanji\t254705482840\t12
Clifton Kelvin Makokha\tJava House\t254706791713\t10
Collen Elizabeth Ojiambo\tJava House\t254713513505\t12
Collins Ofula Mabwa\tHigchem\t254728881997\t7
Cynthia Awuor\tPwani Oil Products\t254712228075\t12
Cyril Mari\tSC Johnson\t254712030740\t12
DENIS MUCHANGI WANJA\tGCB-TDs\t254794033145\t12
DIANA MUSE\tTF-WSL\t254734506803\t12
Damaris Wea\tTF-MT\t254726419723\t12
Daniel Mwangi maina\tTF-MT\t254700081138\t12
Daniel Ombui Mayaka\tJava House\t254722620252\t12
Daniel musyoka\tTF-MT\t254757149134\t12
Dennis Mbindyo Mwamuli\tGCB-MT\t254710117057\t12
Diana Nanjala wafula\tTF-MT\t254703403543\t12
Divyan Dorcas\tPwani Oil Products\t254715806000\t12
Dorcas Mukenyi\tGCB-MT\t254722591283\t4
Dorine Anyango Odongo\tTF-MT\t254740949505\t1
Douglas lidoli lidundu\tTF-MT\t254701962595\t12
EDDY NYANGORI\tHQ\t254757695125\t4
ESTHER AWUOR AGUTU\tGCB-TDs\t254793749582\t12
Ebby Kageha lomosi\tTF-MT\t254723470204\t12
Edith Kabera\tPwani Oil Products\t254791443251\t12
Edwin Ondieki Kiyaka\tJava House\t254726415994\t12
Elizabeth Kaluki mbithe\tTF-MT\t254715187418\t12
Elizabeth Silvia Botuba\tTF-MT\t254794439025\t12
Elizabeth matinde\tTF-MT\t254798356416\t12
Elphas Okocha Ondu\tGCB-MT\t254729428020\t1
Elvis Shikuku\tTF-MT\t254758937004\t12
Emiliana mwanaidi\tGCB-MT\t254712245490\t12
Emily Mueni Mutua\tSC Johnson\t254797047267\t11
Emily Nanjala Wafula\tHigchem\t254725770757\t12
Emily Waithera Njenga\tJava House\t254748812454\t12
Emma Watindi\tTF-MT\t254725517272\t11
Emmanuel Mike Ochieng\tJava House\t254791993488\t12
Esther Wangari Karanja\tJava House\t254727864691\t12
Esther Wanjiku\tTF-MT\t254704900575\t12
Esther syokau mosyoki\tTF-MT\t254706416040\t11
Eugene Daudi Aura\tJava House\t254708053597\t12
Eugene Ochieng\tTF-MT\t254714314502\t12
Eunice Makona\tPwani Oil Products\t254714910135\t12
Eunice Wambui\tTF-MT\t254790534395\t12
Evaperpetual Wambui Maina\tJava House\t254708124904\t12
Evelyne Mpinda Kinyua\tGCB-MT\t254725131173\t12
Everlyne mukoya Stephen\tPwani Oil Products\t254712585068\t12
Faith Atieno\tTF-MT\t254746213963\t12
Faith Njeri Kibungi\tHigchem\t254727809152\t7
Farida Olesi\tSC Johnson\t254707693393\t12
Fedinand Kafwa\tSC Johnson\t254705422865\t12
Felister Gatwiri Muriithi\tJava House\t254706755736\t12
Francis Gacheru\tGCB-TDs\t254794496291\t9
Francis Omari\tJava House\t254745603621\t7
Fridah Gastaiti\tTF-MT\t254799086022\t12
Geoffrey Matata Mbeva\tGCB-MT\t254705868600\t4
Getrude kisala\tTF-MT\t254791803310\t12
Gladys Kinuthia\tJava House\t254721270638\t12
Gorrety Adhiambo Otieno\tPwani Oil Products\t254715557248\t12
Grace muthoni chege\tGCB-MT\t254794139535\t4
Hannah Warukira Mwangi\tSC Johnson\t254722781801\t12
Hannah wanjiku\tSC Johnson\t254705420995\t12
Hellen Achieng Onyango\tPwani Oil Products\t254724570228\t12
Hilda Esende Lugangi\tSC Johnson\t254728237135\t12
Hillary nzive kasiva\tGCB-MT\t254758090618\t12
Hydrick Kipkorir\tJava House\t254740614931\t2
Hyphine chepkoech Mutai\tPwani Oil Products\t254792797417\t7
Irene Ogutu\tTF-MT\t254713267315\t12
Irene Waeni Mwangangi\tHigchem\t254708826384\t7
Isaac Ombati Rioba\tHigchem\t254791000506\t6
JANEDRIX AKINYI SADAKA\tHQ\t254720230302\t12
JANET WAIRIMU\tTF-WSL\t254112489139\t11
JECINTA KARANJA\tTF-WSL\t254710234668\t12
JOACHIM BACHWA BACHWA\tGCB-TDs\t254793704994\t12
Jacinta Apondi\tTF-MT\t254791885018\t12
Jack Omondi Juma\tPwani Oil Products\t254728948392\t12
Jackline Kavere Ayiga\tTF-MT\t254723176180\t12
Jackline Njeri chomba\tTF-MT\t254791074638\t12
Jackline Wanza Muthoka\tJava House\t254743109054\t10
Jane Wairimu\tTF-MT\t254721337497\t12
Jane wanjiru\tTF-MT\t254799336869\t12
Janevick moraa\tTF-MT\t254797393751\t10
Jedida Njoki Kinyanjui\tJava House\t254717970032\t11
Jeff Otieno Maina\tJava House\t254759005672\t11
Jeniffer Wanjira Ndung'u\tJava House\t254713961462\t9
Joan Anyango Otewa\tHigchem\t254743855214\t7
Joan Atieno Odhiambo\tGCB-MT\t254715840200\t12
Joan Ensha Wairimu\tJava House\t254716399736\t3
Joan wambui\tGCB-MT\t254729559419\t11
John Adiel\tPwani Oil Products\t254702226878\t12
John Mwangi\tTF-MT\t254712002326\t12
Joseph Chege\tJava House\t254790587934\t1
Joseph Mumanyi\tTF-MT\t254790467359\t9
Joshua mwangi iguna\tSC Johnson\t254792529926\t12
Judith Oweya Lukale\tSC Johnson\t254724246871\t12
Kendy Njeri\tJava House\t254768857393\t1
LAZARUS OKECHI\tHQ\t254717873746\t4
LINDA NALIAKA JUMA\tTF-WSL\t254745048989\t11
LUCY NYAMBURA\tTF-WSL\t254794465519\t12
Laura Imali\tPwani Oil Products\t254704803138\t12
Lena Cherono\tSC Johnson\t254704089792\t2
Lena Samuel\tSC Johnson\t254729238816\t9
Lilian Adhiambo Randa\tJava House\t254712496208\t12
Lilian muchuma\tPwani Oil Products\t254726022396\t12
Linet oduor\tPwani Oil Products\t254798252374\t12
Loureen Anyango Agutu\tTF-MT\t254708201260\t12
Lucy Mwende Mbatha\tPwani Oil Products\t254705890519\t3
Lydiah Nyaanga Osengo\tPwani Oil Products\t254728411784\t12
MARY ATIENO\tTF-WSL\t254797673851\t12
Manase Karanja Thuo\tTF-MT\t254715114790\t1
Mariam Juma\tJava House\t254720821197\t12
Marion Waheto\tHigchem\t254705009433\t4
Mark Alema Mbeche\tTF-MT\t254114280620\t12
Marlon Ang'undu Kikuyu\tPwani Oil Products\t254707780807\t12
Mary Mbinya\tGCB-MT\t254794633071\t6
Mary Wangari\tTF-MT\t254796805933\t12
Mary ngotah\tGCB-MT\t254719203286\t12
Maryanne Wanjiru Kariuki\tTF-MT\t254700843518\t12
Maureen Gathiru Mwaniki\tJava House\t254713249624\t12
Maureen Njeri\tSC Johnson\t254745163615\t12
Maureen Owino\tPwani Oil Products\t254727342240\t12
Maureen Wanjiru Kiarie\tHigchem\t254704713325\t4
Meggiling Abuga Nyakerario\tPwani Oil Products\t254797370753\t12
Melvin Mumo\tTF-MT\t254798170129\t12
Merceline Adhiambo\tPwani Oil Products\t254799156143\t12
Mercy Achieng Onyango\tTF-MT\t254718707750\t12
Mercy Chepkemoi\tTF-MT\t254724898036\t12
Mercy Nabulo Khabala\tHigchem\t254716186668\t7
Mercy Wambui Njer\tGCB-MT\t254758146283\t12
Metrine Cherop Chumo\tPwani Oil Products\t254713382896\t12
Milcah Otiende\tPwani Oil Products\t254717554074\t7
Milka Waweru Nyambura\tTF-MT\t254720240532\t12
Milka Wawuda Mwang'ombe\tSC Johnson\t254702444294\t12
Millianna Anyango Sadaka\tHigchem\t254712030862\t7
Mokua Frankline\tSC Johnson\t254703290771\t12
Mourin wangui karomo\tTF-MT\t254707418242\t12
Mourine Akoth\tTF-MT\t254790618095\t12
Naomi Jeruto Tanui\tTF-MT\t254718029803\t12
Naomi Mwango Abenga\tPwani Oil Products\t254714340091\t12
Nelson Miruka Kiyondi\tHigchem\t254719850450\t7
Nelson karani\tGCB-MT\t254710116146\t4
Nyongesa rendson wea\tTF-MT\t254748428838\t12
OBATIAH WEA MAKHANU\tGCB-TDs\t254700000000\t3
Odiembo Yvonne\tPwani Oil Products\t254714985072\t12
Orwa Diana Atieno\tPwani Oil Products\t254797741486\t12
Oscar kipkoech Ruto\tSC Johnson\t254791696314\t12
Owen Muthee Waithaka\tPwani Oil Products\t254715859835\t12
Oyoyo Yvonne Bentar\tPwani Oil Products\t254718776124\t12
PASCALINE NJOKI\tTF-WSL\t254742855407\t12
PATRIC TITO\tHQ\t254725296313\t12
PAUL KHAEMBA WAFULA\tGCB-TDs\t254714773661\t11
PAULINE MURATHI\tTF-WSL\t254724413849\t12
PERIS WAITHERA GIKURU\tGCB-TDs\t254792631714\t10
PRUDENCE ACHIENG WANYANGU\tTF-WSL\t254758956417\t12
Pamela Awuor Nyadodo\tTF-MT\t254726975742\t12
Patrick Kabiu Waweru\tSC Johnson\t254708103028\t5
Patrick Sifuna Wanjala\tPwani Oil Products\t254724057189\t12
Pauline Wambui Masila\tJava House\t254702532325\t12
Peninah awuor olang'o\tTF-MT\t254741193865\t12
Peter Olonde\tPwani Oil Products\t254705815217\t12
Peter omoro\tTF-MT\t254794030049\t12
Phesial Jaramogi Ooyi\tSC Johnson\t254114557464\t12
Philip Etale\tTF-MT\t254707850501\t12
Phoebe Anyango\tPwani Oil Products\t254791708374\t12
Postine Atieno\tPwani Oil Products\t254768446521\t12
Priscah Anjemo Injili\tPwani Oil Products\t254758941181\t12
Protus Ojuma\tTF-MT\t254748787525\t10
Purity Opiyo Anyango\tTF-MT\t254723513311\t1
ROSE LUMONYA SAIDI\tPwani Oil Products\t254795542696\t12
Rachael Gathoni wangigi\tTF-MT\t254724590562\t2
Rebbecca Kaunda\tSC Johnson\t254713888499\t12
Richard Okach Osero\tGCB-TDs\t254728493706\t3
Risper Moraa Momanyi\tTF-MT\t254720807703\t5
Robert Kariuki Macharia\tHigchem\t254722167594\t7
Robert Muthui Matheka\tGCB-MT\t254717232519\t12
SAID ROSELINE HERI\tTF-WSL\t254706438845\t12
SHARROW IMAMI\tGCB-TDs\t254799335156\t12
SHEILA ADISA VOLEMI\tPwani Oil Products\t254724136382\t12
STEPHANIE WANJIRU\tGCB-TDs\t254119438530\t4
Samuel Kikweo Nthenya\tPwani Oil Products\t254728385415\t3
Samuel Njeru Njiru\tJava House\t254728385416\t12
Samuel onyango\tTF-MT\t254741869711\t5
Samwel Erick Odhiambo\tJava House\t254790842700\t12
Scholastica kilonzi\tTF-MT\t254728621888\t12
Shania Joy\tTF-MT\t254768760087\t8
Sharon Cherono\tPwani Oil Products\t254703718705\t12
Sherine Atieno Otieno\tAntonia\t254798234037\t6
Sophia Nyamoita Mokaya\tPwani Oil Products\t254796832800\t12
Specioza Matitsa\tJava House\t254114765559\t1
Stephen Mwalimu\tGCB-MT\t254792005251\t11
Stephen Mwose\tGCB-MT\t254758625054\t3
Stephen Wesonga Ouma\tTF-MT\t254701267867\t12
Stepheny Keziah Wambui Mwangi\tAntonia\t254740346160\t6
Sylvia Agosa\tJava House\t254792974754\t7
TABITHA WANJIKU\tTF-WSL\t254746447092\t12
Telvin gachanja\tTF-MT\t254725520403\t6
Teresia Muthoni Kariuki\tTF-MT\t254705674215\t12
Teresia mueni kiama\tKanji\t254721905818\t12
Thomas Felix Mwatu\tHigchem\t254714908510\t7
VIVIAN ATIENO OWUONDA\tGCB-TDs\t254728707298\t2
Valary Chepkoech Bii\tTF-MT\t254713053656\t12
Vallary Akinyi\tTF-MT\t254798627223\t5
Veronica Mukolwe\tSC Johnson\t254713878628\t12
Victoria wangechi Mugwe\tSC Johnson\t254769643771\t12
Vincent Otieno Okello\tTF-MT\t254759323488\t12
Vonter Moses Amuto\tTF-MT\t254798314041\t12
Wamuyu Irene Wairimu\tJava House\t254719606834\t12
Wanga Atieno Beryl\tHigchem\t254717424610\t7
Whitney Arot Aturae\tTF-MT\t254717623723\t5
Wicklife Okemwa Nyangaresi\tHigchem\t254710317285\t3
Willis Ogumbo othiambo\tTF-MT\t254795982429\t12
Winfred mwende john\tSC Johnson\t254724946908\t10
Zachary Joel Moriasi\tSC Johnson\t254797224792\t8
Doric atieno\tKanji\t254757794116\t12
Peter Omondi\tGCB-MT\t254702032905\t12
Purity Wambui\tTF-MT\t254705671664\t12
Purity Ndunda\tGCB-MT\t254796493669\t12
Margaret Wanjuru\tPwani Oil Products\t254745256449\t3
Purity Mukami Murithi\tJava House\t254790416536\t2
Austine Onyango\tTF-LM\t254718945097\t2
CHRIS IBRAHIM\tTF-LM\t254768159717\t10
COLLINS OMONDI OTIENO\tTF-LM\t254743350205\t3
Dennis kithuka mukiti\tTF-LM\t254719799029\t8
EMMAH ADHIAMBO WASWA\tTF-LM\t254726665000\t12
EVANS MWAITA NGOMA\tTF-LM\t254721125042\t12
Edna Atieno Misenya\tTF-LM\t254713093164\t2
GEORGE ODHIAMBO OWUOTH\tTF-LM\t254721126408\t12
George Mbithi\tTF-LM\t254710686072\t12
Gladys Wangeci\tTF-LM\t254713965956\t12
Gladys nyaga\tTF-LM\t254741440422\t12
INGAVI JULIUS SESEDA\tTF-LM\t254714126693\t12
INNOLYNE AGUTU ANYANGO\tTF-LM\t254702713892\t12
IRENE NTHAMBI PETER\tTF-LM\t254725107494\t2
JOAN WANJIRA MAINA\tTF-LM\t254704119669\t12
Josiah Manua Misiani\tTF-LM\t254702517627\t12
KEFA MURIMI WAMBETI\tTF-LM\t254724358530\t12
Kevin Murimi Mugo\tTF-LM\t254724282200\t4
Kipkemboi Kennedy\tTF-LM\t254726540043\t12
LUKA KANJA MUTHUI\tTF-LM\t254711651641\t1
Laura Akumu Barasa\tTF-LM\t254705915272\t12
Leah Wangui Njeri\tTF-LM\t254727324882\t12
Lucy Muhanji\tTF-LM\t254718877526\t12
MOSES KIPKEMBOI MELI\tTF-LM\t254769955501\t8
MUENI KISINGU\tTF-LM\t254710965826\t12
Maria Mwende Mutua\tTF-LM\t254719663344\t2
Mary Ann Kabura Njoroge\tTF-LM\t254797483297\t4
Mercy Mwikali Muthio\tTF-LM\t254796452124\t12
PATRICK WAHOME NDIRANGU\tTF-LM\t254721568749\t3
PURITY WANGENCHI KARIUKI\tTF-LM\t254742430756\t12
Peter Ondieki Onyoni\tTF-LM\t254726497733\t12
RACHAL WATA\tTF-LM\t254700009886\t2
Ruth Amollo Nyagun\tTF-LM\t254708922871\t12
Sally Kanaiza Barasa\tTF-LM\t254725308281\t12
Salome Kalekye\tTF-LM\t254741141418\t1
Susan Wambui Ndung'u\tTF-LM\t254725216595\t12
Teresa Mwihaki Gichuki\tTF-LM\t254718732286\t12
Trevor Luga\tTF-LM\t254791775466\t3
Wairimu Loise\tTF-LM\t254704739176\t12
Phylis Khayenga Barasa\tTF-LM\t254710205227\t12
Hilly Bashri\tTF-LM\t254723694704\t1"""
'''# Convert TF-MT list to SEED_TXT format
# Paste your list into tfmt.txt first
lines = []
out = []
for line in lines:
    parts = [p.strip() for p in line.split('\t')]
    # parts = [No, Code, Project, Date, Name, F1, F2, F3, F4, F5, F6, F7]
    if len(parts) < 5:
        continue
    code = parts[1] if len(parts) > 1 else ''
    project = parts[2] if len(parts) > 2 else 'TF-MT'
    date = parts[3] if len(parts) > 3 else ''
    name = parts[4] if len(parts) > 4 else ''
    fields = parts[5:12]
    # pad to 9 fields like your app expects
    while len(fields) < 9:
        fields.append('')
    seed = f"{code}|{project}|{date}|{name}|" + "|".join(fields)
    out.append(seed)

with open('mpesa.txt','w') as f:
    f.write("\n".join(out))

print(f"Done - {len(out)} lines ready in mpesa.txt")
print("Check for duplicate codes before pasting!")
# BENEFICIARIES - from sheet, 14 records
# === PROJECTS - Dec 2025 to Oct 2026 - Total 990900 / 3303 transactions ===
PROJECT_TOTALS={"Pwani":220200,"Java House":106200,"SC Johnson":101400,"Kanji":9900,"HQ":14100,"GCB-MT":56700,"TF-WS":49200,"TF-LM":122400,"TF-MT":236100,"GCB-TDs":41100,"Higchem":30000,"Antonia":3600}
PROJECT_TRANSACTIONS={"Pwani":734,"Java House":354,"SC Johnson":338,"Kanji":33,"HQ":47,"GCB-MT":189,"TF-WS":164,"TF-LM":408,"TF-MT":787,"GCB-TDs":137,"Higchem":100,"Antonia":12}
PROJECT_MONTHLY={"Pwani":[21000,20400,21300,21000,21300,21600,21300,21600,20700,15300,14700],"Java House":[9000,9600,9900,9900,9600,9300,9600,9300,9900,9900,10200],"SC Johnson":[10500,9600,10200,9900,9900,9300,8400,8700,8700,8100,8100],"Kanji":[900,900,900,900,900,900,900,900,900,900,900],"HQ":[1200,1200,1200,1200,1200,1200,1200,1200,1500,1500,1500],"GCB-MT":[4500,4500,4800,4800,4800,4500,6000,5100,6000,5700,6000],"TF-WS":[4800,5100,4800,4800,4800,4500,4500,4200,3900,3900,3900],"TF-LM":[12300,12300,11700,11700,12600,9300,9000,9900,10200,12000,11400],"TF-MT":[19800,20700,21900,22200,21300,21300,21900,21900,22200,21900,21000],"GCB-TDs":[2700,3000,3000,3300,3600,3600,3600,3600,4800,5100,4800],"Higchem":[0,0,0,0,0,4800,5100,5100,5400,4800,4800],"Antonia":[0,0,0,0,0,0,900,900,600,600,600]}
PROJECT_MONTHS=["DEC","JAN","FEB","MAR","APR","MAY","JUN","JUL","AUG","SEP","OCT"]
# SHAREOUT - 2025 AND BELOW = 11 MONTHS, 2026 = PRO-RATED BY JOIN MONTH
TOTAL_MEMBERS = 271
MONTHLY_CONTRIBUTION = 300
FULL_MONTHS = 11  # JAN - NOV, drop DEC

# 2025 and below = full
EXPECTED_2025_AND_BELOW = FULL_MONTHS * MONTHLY_CONTRIBUTION  # 11 * 300 = 3300

# 2026 joiners - JAN upto now = JAN-NOV = 11 months max
# =================================================
# SHAREOUT TABLE - IN THIS FORMAT
# Joined 2026 | Months | Expected
# Joined 2025 and below = 11 / 3300 for both 2025 and 2026
# =================================================

MONTHLY_CONTRIBUTION = 300
# SHAREOUT TABLE - IN THIS FORMAT
# Joined 2026 | Months | Expected
SHAREOUT_2026_TABLE = [
    {"joined": "JAN 2026", "months": 11, "expected": 3300},
    {"joined": "FEB 2026", "months": 10, "expected": 3000},
    {"joined": "MAR 2026", "months": 9,  "expected": 2700},
    {"joined": "APR 2026", "months": 8,  "expected": 2400},
    {"joined": "MAY 2026", "months": 7,  "expected": 2100},
    {"joined": "JUN 2026", "months": 6,  "expected": 1800},
    {"joined": "JUL 2026", "months": 5,  "expected": 1500},
    {"joined": "AUG 2026", "months": 4,  "expected": 1200},
    {"joined": "SEP 2026", "months": 3,  "expected": 900},
    {"joined": "OCT 2026", "months": 2,  "expected": 600},
    {"joined": "NOV 2026", "months": 1,  "expected": 300},
    {"joined": "DEC 2026", "months": 0,  "expected": 0},
]

# Joined 2025 and below = 11 / 3300 for both 2025 and 2026
def months_for_member(join_year, join_month, shareout_year):
    # 2025 and below = always 11 months
    if join_year <= 2025:
        return 11
    # 2026 joiner, 2025 shareout = 0 (not yet joined)
    if join_year == 2026 and shareout_year == 2025:
        return 0
    # 2026 joiner, 2026 shareout = 12 - join_month
    # JAN = 11, FEB = 10 ... NOV = 1, DEC = 0
    if join_year == 2026 and shareout_year == 2026:
        return 12 - join_month
    return 11

def expected_for_member(join_year, join_month, shareout_year):
    months = months_for_member(join_year, join_month, shareout_year)
    return months * MONTHLY_CONTRIBUTION
    # Joined in 2026, shareout for 2025 = 0, not yet joined
    if join_year == 2026 and shareout_year == 2025:
        return 0
    # Joined 2025 and below = full 11 months, for both 2025 and 2026
    if join_year <= 2025:
        return FULL_MONTHS
    # Joined in 2026, shareout for 2026 = pro-rated
    if join_year == 2026 and shareout_year == 2026:
        return MONTHS_FOR_2026_JOINERS.get(join_month, 0)
    return 0

def expected_for_member(join_year, join_month, shareout_year):
    months = months_for_member(join_year, join_month, shareout_year)
    return months * MONTHLY_CONTRIBUTION

# Examples
# Joined 2024 -> 2025: 3300, 2026: 3300, Total: 6600
# Joined 2025 -> 2025: 3300, 2026: 3300, Total: 6600
# Joined MAR 2026 -> 2025: 0, 2026: 2700, Total: 2700
# Joined SEP 2026 -> 2025: 0, 2026: 900, Total: 900
TOTAL_MEMBERS = 271
MONTHS_PER_YEAR = 11
MONTHLY_CONTRIBUTION = 300
EXPECTED_PER_MEMBER_PER_YEAR = MONTHS_PER_YEAR * MONTHLY_CONTRIBUTION
TOTAL_EXPECTED_PER_YEAR = TOTAL_MEMBERS * EXPECTED_PER_MEMBER_PER_YEAR
YEARS = [2025, 2026]
TABULATION = {
    year: {
        "members": TOTAL_MEMBERS,
        "months": MONTHS_PER_YEAR,
        "expected_per_member": EXPECTED_PER_MEMBER_PER_YEAR,
        "total_expected": TOTAL_EXPECTED_PER_YEAR,
    }
    for year in YEARS
}
TOTAL_2_YEARS_PER_MEMBER = EXPECTED_PER_MEMBER_PER_YEAR * 2
TOTAL_2_YEARS_ALL = TOTAL_EXPECTED_PER_YEAR * 2
PROJECTS_TOTAL=990900
PROJECTS_TRANSACTIONS_TOTAL=3303
# === FARES - Total 33500 + 2400 = 35900 ===
FARES_LIST=[{"name":"EUNICE MAKONA","phone":"0714910135","amount":1200,"transactions":100},{"name":"HELLEN ONYANGO","phone":"724570228","amount":1200,"transactions":100},{"name":"CAREN CHONGE","phone":"710427468","amount":900,"transactions":100},{"name":"ANTONY MWENDIA","phone":"","amount":1500,"transactions":100},{"name":"GLADYS NYAGA","phone":"","amount":1500,"transactions":100},{"name":"Marlon K. Ang'undu","phone":"","amount":1200,"transactions":100},{"name":"Gladys Wambaire Kinuthia","phone":"","amount":1200,"transactions":100},{"name":"Evapertual Wambui","phone":"","amount":1200,"transactions":100},{"name":"Catheine Ogutu","phone":"","amount":1700,"transactions":100},{"name":"Ebby Lomoi","phone":"","amount":1700,"transactions":100},{"name":"Jackline Ayiga","phone":"","amount":1700,"transactions":100},{"name":"Esther Marenya","phone":"","amount":1600,"transactions":100},{"name":"George Odhiambo","phone":"","amount":1400,"transactions":100},{"name":"Kiplimo","phone":"","amount":4200,"transactions":100},{"name":"Maureen Njeri Kamunyu","phone":"","amount":1500,"transactions":100},{"name":"Eunice Wairimu","phone":"","amount":2000,"transactions":100},{"name":"Victoria Wangechi Mugwe","phone":"","amount":2000,"transactions":100},{"name":"Names","phone":"","amount":500,"transactions":100},{"name":"Marlon K. Ang'undu","phone":"","amount":600,"transactions":100},{"name":"Patrick Macharia Mugo","phone":"","amount":600,"transactions":100},{"name":"Stepheny Keziah Wambui Mwangi","phone":"","amount":600,"transactions":100},{"name":"Catherine Awino Agutu","phone":"","amount":2400,"transactions":100},{"name":"Damaris Muyoki Wekesa","phone":"","amount":600,"transactions":100},{"name":"Benta Achieng Muruka","phone":"","amount":500,"transactions":100}]
FARES_TOTAL=33500
FARES_TRANSACTIONS=2400
FARES_WITH_TRANSACTIONS=35900
# === BENEFICIARIES - Total 419075 + 1400 = 420475 ===
BENEFICIARIES_LIST=[{"code":"BEN-001","name":"ROSE Lumonya SAIDI","project":"POPL","reason":"Death-Father","date":"Dec-25","amount":40000,"transactions":100},{"code":"BEN-002","name":"Nostar","project":"TF","reason":"Loss of earning","date":"Dec-25","amount":19000,"transactions":100},{"code":"BEN-003","name":"SUSAN NDUNGU","project":"TF","reason":"Death-Father","date":"Jan-26","amount":40000,"transactions":100},{"code":"BEN-004","name":"Irene Wairimu","project":"Java","reason":"Death-Guardian","date":"May-26","amount":40000,"transactions":100},{"code":"BEN-005","name":"Mercy Mwende","project":"GCB","reason":"Loss of earning","date":"May-26","amount":11075,"transactions":100},{"code":"BEN-006","name":"Damarais Muyoka","project":"TF","reason":"Death-Father","date":"May-26","amount":40000,"transactions":100},{"code":"BEN-007","name":"Ruth Amollo Nyangun","project":"","reason":"Death-Father","date":"Jun-26","amount":40000,"transactions":100},{"code":"BEN-008","name":"Sheila Okomo","project":"TF","reason":"Loss of earning","date":"May","amount":9000,"transactions":100},{"code":"BEN-009","name":"Sheila Okomo","project":"TF","reason":"Loss of earning","date":"June","amount":9000,"transactions":100},{"code":"BEN-010","name":"","project":"TF","reason":"Death-Father","date":"","amount":40000,"transactions":100},{"code":"BEN-011","name":"Vivian Moraa","project":"Java","reason":"Loss of earning","date":"","amount":11000,"transactions":100},{"code":"BEN-012","name":"Hannah Wanjiku","project":"TF","reason":"Death-Father","date":"17th August","amount":40000,"transactions":100},{"code":"BEN-013","name":"Sherine Atieno Otieno","project":"Antonia","reason":"Mother-Death","date":"Nov. 2026","amount":40000,"transactions":100},{"code":"BEN-014","name":"Brenda Achieng","project":"TF","reason":"Mother-Death","date":"Nov. 2026","amount":40000,"transactions":100}]
BENEFICIARIES_TOTAL=419075
BENEFICIARIES_TRANSACTIONS=1400
BENEFICIARIES_WITH_TRANSACTIONS=420475
# === BANK / TRANSFER / EXPENDITURES ===
BANK_TRANSACTIONS_COUNT=288
BANK_TRANSACTIONS_FEE=50
BANK_TRANSACTIONS_TOTAL=14400
TRANSFER_AMOUNT=673270
TRANSFER_TRANSACTIONS=466
TRANSFER_FEE=466
BANK_TOTAL=14866
EXPENDITURES=471241
GRAND_TOTAL_2026=25000
BALANCE_BF=250000
BALANCE_END_YR=250000
BENEFICIARIES = [
    {"code": "BEN-001", "name": "ROSE Lumonya SAIDI", "project": "POPL", "reason": "Death-Father", "date": "Dec-25", "amount": 40000, "transaction": 100},
    {"code": "BEN-002", "name": "Nostar", "project": "TF", "reason": "Loss of earning", "date": "Dec-25", "amount": 19000, "transaction": 100},
    {"code": "BEN-003", "name": "SUSAN NDUNGU", "project": "TF", "reason": "Death-Father", "date": "Jan-26", "amount": 40000, "transaction": 100},
    {"code": "BEN-004", "name": "Irene Wairimu", "project": "Java", "reason": "Death-Guardian", "date": "May-26", "amount": 40000, "transaction": 100},
    {"code": "BEN-005", "name": "Mercy Mwende", "project": "GCB", "reason": "Loss of earning", "date": "May-26", "amount": 11075, "transaction": 100},
    {"code": "BEN-006", "name": "Damarais Muyoka", "project": "TF", "reason": "Death-Father", "date": "May-26", "amount": 40000, "transaction": 100},
    {"code": "BEN-007", "name": "Ruth Amollo Nyangun", "project": "", "reason": "Death-Father", "date": "Jun-26", "amount": 40000, "transaction": 100},
    {"code": "BEN-008", "name": "Sheila Okomo", "project": "TF", "reason": "Loss of earning", "date": "May", "amount": 9000, "transaction": 100},
    {"code": "BEN-009", "name": "Sheila Okomo", "project": "TF", "reason": "Loss of earning", "date": "June", "amount": 9000, "transaction": 100},
    {"code": "BEN-010", "name": "UNKNOWN - fill name", "project": "TF", "reason": "Death-Father", "date": "", "amount": 40000, "transaction": 100},
    {"code": "BEN-011", "name": "Vivian Moraa", "project": "Java", "reason": "Loss of earning", "date": "", "amount": 11000, "transaction": 100},
    {"code": "BEN-012", "name": "Hannah Wanjiku", "project": "TF", "reason": "Death-Father", "date": "17th Aug", "amount": 40000, "transaction": 100},
    {"code": "BEN-013", "name": "Sherine Atieno Otieno", "project": "Antonia", "reason": "Mother-Death", "date": "Nov-2026", "amount": 40000, "transaction": 100},
    {"code": "BEN-014", "name": "Brenda Achieng", "project": "TF", "reason": "Mother-Death", "date": "Nov-2026", "amount": 40000, "transaction": 100},
]
HISTORY = [
   {"code": "HIST-001", "category": "Bank Transactions", "detail": "288 x 50.00", "amount": 14400, "transaction": 0},
   {"code": "HIST-002", "category": "Bank Transactions", "detail": "Transfer of 673270.00", "amount": 466, "transaction": 0},
   {"code": "HIST-003", "category": "Fares", "detail": "Fares total - 24 members", "amount": 33500, "transaction": 2400},
   {"code": "HIST-004", "category": "Beneficiaries", "detail": "14 beneficiaries paid", "amount": 419075, "transaction": 1400},
]
GRAND_TOTAL = 1240900
TOTAL_EXPENDITURES = 471241
BALANCE = 769659
PERIODS=[{"label":"Oct 2024 - Dec 2025","total":1404000,"beneficiaries":463000,"fares":31625,"detail":"Pwani 310,500 | Java 123,600 | SC Johnson 139,200 | Kaysalt 72,900 | Kanji 12,600 | HQ 15,900 | GCB-MT 69,900 | TF-WS 71,100 | TF-LM 173,100 | TF-MT 259,500 | Kenafric 96,900 | GCB-TDs 51,000 | LAB 7,800"},{"label":"Dec 2025 - Nov 2026","total":1240900,"beneficiaries":419075,"fares":33500,"detail":"Projects 990900 | Pwani 220200 | Java House 106200 | SC Johnson 101400 | Kanji 9900 | HQ 14100 | GCB-MT 56700 | TF-WS 49200 | TF-LM 122400 | TF-MT 236100 | GCB-TDs 41100 | Higchem 30000 | Antonia 3600 | Fares 33500+2400=35900 | Beneficiaries 419075+1400=420475 | Bank 14400+466=14866 | Transfer 673270 | Expenditures 471241 | BF 769659 | END YR 519659"}]
SEED_DATA=[tuple((l.split('|')+['']*13)[:13]) for l in SEED_TXT.strip().splitlines()]
def clean(v):
 if v is None: return ""
 s=str(v).strip()
 if s.upper() in ("NA","N/A","-","NONE","LATER","NULL","NIL"): return ""
 if "will give" in s.lower() or "will provide" in s.lower(): return ""
 return s
def make_email(n,staff):
 p=[x for x in n.lower().replace(".","").split() if x.isalpha()]
 return f"{p[0]}.{p[-1]}@figbrands.co.ke" if len(p)>=2 else f"{p[0] if p else 'member'}.{staff}@figbrands.co.ke"
import re
def parse_join(s):
    if not s: return None
    s=str(s).strip().lower();months={"jan":1,"feb":2,"mar":3,"apr":4,"may":5,"jun":6,"jul":7,"aug":8,"sep":9,"oct":10,"nov":11,"dec":12}
    m=re.search(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})",s)
    if m:
        d,mo,y=int(m.group(1)),int(m.group(2)),int(m.group(3))
        if mo>12: d,mo=mo,d
        return (y,mo)
    m=re.search(r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s*(\d{1,2})(?:st|nd|rd|th)?\s*(\d{4})",s)
    if m: return (int(m.group(3)),months[m.group(1)[:3]])
    m=re.search(r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s*(\d{4})",s)
    if m: return (int(m.group(2)),months[m.group(1)[:3]])
    m=re.search(r"(\d{4})",s)
    if m: return (int(m.group(1)),1)
    return None
def parse_join(s):
    s = (s or "").upper()
    m = 1
    if "JAN" in s:
        m = 1
    elif "FEB" in s:
        m = 2
    elif "MAR" in s:
        m = 3
    elif "APR" in s:
        m = 4
    elif "MAY" in s:
        m = 5
    elif "JUN" in s:
        m = 6
    elif "JUL" in s:
        m = 7
    elif "AUG" in s:
        m = 8
    elif "SEP" in s:
        m = 9
    elif "OCT" in s:
        m = 10
    elif "NOV" in s:
        m = 11
    elif "DEC" in s:
        m = 12
    y = 2026
    f = re.search(r"20\d\d", s)
    if f:
        y = int(f.group(0))
    return y, m   

def months_active(d):
    try:
        if d.get("months"):
            return max(1, min(12, int(float(d.get("months")))))
        raw = str(d.get("month_joined") or d.get("joined") or d.get("join_date") or d.get("date_joined") or "1")
        parts = raw.replace("/", "-").replace(" ", "-").split("-")
        jm = int(parts[-1]) if len(parts) > 1 else int(parts[0])
        return 13 - jm if 1 <= jm <= 12 else 12
    except:
        return 12

def calc_shares():
    c = get_db()
    try:
        rows = c.execute("SELECT id,staff_no,full_names,project,email,month_joined,phone FROM users ORDER BY full_names").fetchall()
    except:
        rows = []
    finally:
        c.close()
    out = []
    for r in rows:
        mo = months_active(r)
        out.append({"id": r["id"], "code": r["staff_no"], "name": r["full_names"], "full_names": r["full_names"], "project": r["project"], "email": r["email"], "phone": r["phone"], "month_joined": r["month_joined"], "months": mo})
    tm = sum(x["months"] for x in out)
    tc = DISTRIBUTABLE
    rate = DISTRIBUTABLE / tm if tm else 0
    for x in out:
        x["per_month"] = round(rate, 2)
        x["share"] = round(x["months"] * rate, 2)
    diff = round(DISTRIBUTABLE - sum(x["share"] for x in out), 2)
    if out and diff:
        out[0]["share"] = round(out[0]["share"] + diff, 2)
    out.sort(key=lambda x: x["share"], reverse=True)
    return out, tc, tm, rate
   
def get_db():
 c=sqlite3.connect(DB,timeout=10,check_same_thread=False,isolation_level=None);c.row_factory=sqlite3.Row
 try: c.execute("PRAGMA journal_mode=WAL;");c.execute("PRAGMA busy_timeout=10000;")
 except: pass
 return c
def add_user(c,staff,names,project,month,father="",mother="",guardian="",spouse="",k1="",k2="",k3="",k4="",k5="",photo=""):
 staff=clean(staff);names=clean(names);project=norm_project(project)
 if not staff or not names: return False
 if c.execute("SELECT id FROM users WHERE staff_no=?",(staff,)).fetchone(): return False
 if c.execute("SELECT id FROM users WHERE lower(full_names)=lower(?)",(names,)).fetchone(): return False
 email=make_email(names,staff)
 if c.execute("SELECT id FROM users WHERE email=?",(email,)).fetchone(): email=f"member.{staff}@figbrands.co.ke"
 c.execute("INSERT INTO users (staff_no,full_names,project,email,password,api_key,month_joined,father_id,mother_id,guardian_id,spouse_id,kid1,kid2,kid3,kid4,kid5,photo) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(staff,names,project,email,generate_password_hash(staff),"fig_"+secrets.token_hex(12),clean(month),clean(father),clean(mother),clean(guardian),clean(spouse),clean(k1),clean(k2),clean(k3),clean(k4),clean(k5),photo));return True
def init_db():
 c=get_db();c.execute('CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, staff_no TEXT, full_names TEXT, project TEXT, email TEXT UNIQUE, password TEXT, role TEXT, phone TEXT, api_key TEXT, is_protected INTEGER DEFAULT 0, month_joined TEXT, father_id TEXT, mother_id TEXT, guardian_id TEXT, spouse_id TEXT, kid1 TEXT, kid2 TEXT, kid3 TEXT, kid4 TEXT, kid5 TEXT, photo TEXT)');c.execute('CREATE TABLE IF NOT EXISTS notifications (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, msg TEXT, created TEXT)');c.execute('CREATE TABLE IF NOT EXISTS support_msgs (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, msg TEXT, created TEXT)');c.execute('CREATE TABLE IF NOT EXISTS community_posts (id INTEGER PRIMARY KEY AUTOINCREMENT, author_name TEXT, author_email TEXT, project TEXT, msg TEXT, created TEXT)');c.execute('CREATE TABLE IF NOT EXISTS community_comments (id INTEGER PRIMARY KEY AUTOINCREMENT, post_id INTEGER, author_name TEXT, author_email TEXT, msg TEXT, created TEXT)');c.execute('CREATE TABLE IF NOT EXISTS community_likes (id INTEGER PRIMARY KEY AUTOINCREMENT, post_id INTEGER, email TEXT, UNIQUE(post_id,email))');c.execute('CREATE TABLE IF NOT EXISTS community_bookmarks (id INTEGER PRIMARY KEY AUTOINCREMENT, post_id INTEGER, email TEXT, UNIQUE(post_id,email))')
 for col in ["month_joined","father_id","mother_id","guardian_id","spouse_id","kid1","kid2","kid3","kid4","kid5","photo"]:
  try: c.execute(f"ALTER TABLE users ADD COLUMN {col} TEXT")
  except: pass
 for col in ["media_type","media_data","repost_of"]:
  try: c.execute(f"ALTER TABLE community_posts ADD COLUMN {col} TEXT")
  except: pass
 for col,typ in [("target","TEXT"),("is_read","INTEGER DEFAULT 0")]:
  try: c.execute(f"ALTER TABLE notifications ADD COLUMN {col} {typ}")
  except: pass
 for r in c.execute("SELECT id, project FROM users").fetchall():
  np=norm_project(r["project"])
  if np!=r["project"]: c.execute("UPDATE users SET project=? WHERE id=?",(np,r["id"]))
 admin=c.execute("SELECT id FROM users WHERE email=?",(ADMIN_EMAIL,)).fetchone()
 if not admin:
  marlon=c.execute("SELECT id FROM users WHERE staff_no=?",("202680",)).fetchone()
  if marlon: c.execute("UPDATE users SET email=?, password=?, role=?, api_key=?, is_protected=1 WHERE id=?",(ADMIN_EMAIL,generate_password_hash(ADMIN_PASS),"Admin",ADMIN_KEY,marlon["id"]))
  else: c.execute("INSERT INTO users (staff_no,full_names,project,email,password,role,phone,api_key,is_protected) VALUES (?,?,?,?,?,?,?,?,?)",("202680","Marlon Ang'undu Kikuyu","Pwani Oil Products",ADMIN_EMAIL,generate_password_hash(ADMIN_PASS),"Admin","0707780807",ADMIN_KEY,1))
 else: c.execute("UPDATE users SET role=?, api_key=?, is_protected=1, password=? WHERE email=?",("Admin",ADMIN_KEY,generate_password_hash(ADMIN_PASS),ADMIN_EMAIL))
 c.execute("DELETE FROM users WHERE email=? AND email != ?",("admin@lonma.com",ADMIN_EMAIL));added=0
 for r in SEED_DATA:
  staff,proj_raw,month,names,father,mother,guardian,spouse,k1,k2,k3,k4,k5=r;project=norm_project(proj_raw);ex=c.execute("SELECT id FROM users WHERE staff_no=?",(clean(staff),)).fetchone()
  if ex: c.execute("UPDATE users SET full_names=?,project=?,month_joined=?,father_id=?,mother_id=?,guardian_id=?,spouse_id=?,kid1=?,kid2=?,kid3=?,kid4=?,kid5=? WHERE staff_no=?",(clean(names),project,clean(month),clean(father),clean(mother),clean(guardian),clean(spouse),clean(k1),clean(k2),clean(k3),clean(k4),clean(k5),clean(staff)));continue
  ex2=c.execute("SELECT id FROM users WHERE lower(full_names)=lower(?)",(clean(names),)).fetchone()
  if ex2: c.execute("UPDATE users SET staff_no=?,project=?,month_joined=?,father_id=?,mother_id=?,guardian_id=?,spouse_id=?,kid1=?,kid2=?,kid3=?,kid4=?,kid5=? WHERE id=?",(clean(staff),project,clean(month),clean(father),clean(mother),clean(guardian),clean(spouse),clean(k1),clean(k2),clean(k3),clean(k4),clean(k5),ex2["id"]));continue
  if add_user(c,staff,names,project,month,father,mother,guardian,spouse,k1,k2,k3,k4,k5): added+=1
 c.commit();c.close();print(f"v113 seeded {added}")
init_db()
@app.after_request
def after(r):
 r.headers.add('Access-Control-Allow-Origin','*');r.headers.add('Access-Control-Allow-Headers','Content-Type,X-API-KEY');r.headers.add('Access-Control-Allow-Methods','GET,POST,DELETE,OPTIONS');return r
@app.route("/favicon.ico")
def favicon(): return '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64"><rect width="64" height="64" rx="10" fill="#0F2A44"/><text x="32" y="42" font-family="Georgia, serif" font-size="24" font-weight="700" fill="#C9A86A" text-anchor="middle">FIG</text></svg>',200,{"Content-Type":"image/svg+xml"}
def shell(title,body):
 return render_template_string('''<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"><title>'''+title+''' - F.I.G BRANDS</title><link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Fraunces:opsz,wght@9..144,600&display=swap" rel="stylesheet"><script>if(!localStorage.getItem('fig_user')&&location.pathname!='/login'&&location.pathname!='/register'){location.href='/login'}function figLogout(){['fig_user','fig_role','fig_name','fig_email'].forEach(k=>localStorage.removeItem(k));location.href='/login'}</script><style>:root{--navy:#0F2A44;--gold:#B9975B;--ink:#111827;--muted:#6B7280;--muted2:#9CA3AF;--line:#E5E7EB;--line2:#F3F4F6;--bg:#F8F9FA;--card:#FFFFFF;--red:#B42318}html{color-scheme:light}html{color-scheme:light}*{box-sizing:border-box}body{font-family:Inter,sans-serif;background:var(--bg);color:var(--ink);margin:0;padding-bottom:140px}h1,h2,h3{font-family:Fraunces,Georgia,serif;font-weight:600;color:var(--navy);margin:0 0 10px}.top{height:58px;background:#fff;display:flex;align-items:center;gap:12px;padding:0 12px;position:sticky;top:0;z-index:20;border-bottom:1px solid var(--line)}.logo{width:40px;height:40px;background:var(--navy);color:#fff;border:0;border-radius:10px;font-family:Fraunces,Georgia,serif;font-weight:600;cursor:pointer}.top small{display:block;font-size:10px;letter-spacing:.14em;color:var(--muted);font-weight:600;text-transform:uppercase}.top b{font-size:15px;color:var(--navy)}.iconbtn{background:#F3F4F6;border:1px solid var(--line);border-radius:999px;width:38px;height:38px;cursor:pointer;position:relative;display:flex;align-items:center;justify-content:center}.avatar{width:38px;height:38px;border-radius:999px;background:var(--navy);color:#fff;display:flex;align-items:center;justify-content:center;font-size:12px;font-weight:700;cursor:pointer}.bellBadge{position:absolute;top:-4px;right:-4px;background:var(--red);color:#fff;min-width:19px;height:19px;border-radius:999px;font-size:11px;display:none;align-items:center;justify-content:center;padding:0 5px;border:2px solid #fff}.bellBadge.show{display:flex}.toplinks{background:#fff;border-bottom:1px solid var(--line);padding:10px 14px;display:flex;gap:16px;flex-wrap:nowrap;overflow-x:auto;white-space:nowrap;position:sticky;top:58px;z-index:15;scrollbar-width:none}.toplinks::-webkit-scrollbar{display:none}.toplinks a{color:#374151;text-decoration:none;font-size:13px;font-weight:600;flex-shrink:0;white-space:nowrap}.page{max-width:1080px;margin:auto;padding:18px 14px 180px}.page>div:last-child{margin-bottom:110px}.card{background:var(--card);border:1px solid var(--line);border-radius:20px;padding:18px;margin-bottom:14px;overflow:hidden;box-shadow:0 1px 3px rgba(0,0,0,.05)}.input{width:100%;height:48px;border:1px solid #D1D5DB;border-radius:12px;padding:0 14px;background:var(--card);color:var(--ink);font-size:14px}label{font-size:12px;font-weight:600;display:block;margin-bottom:6px}.btn{width:100%;height:48px;background:var(--navy);color:#fff;border:0;border-radius:12px;font-weight:600;cursor:pointer}.btn2{display:inline-flex;align-items:center;justify-content:center;min-height:44px;background:var(--navy);color:#fff;padding:10px 18px;border-radius:999px;text-decoration:none;font-weight:600;font-size:13px}.btn2.gold{background:var(--gold);color:#fff}.grid{display:grid;grid-template-columns:1fr 1fr;gap:14px}.kpi{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:16px}.kpi div:first-child{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);font-weight:700}.kpi h2{font-size:28px;margin:10px 0 4px}.hero{background:linear-gradient(135deg,#0F2A44 0%,#1E3A5F 100%);color:#fff;border-radius:20px;padding:20px;padding-bottom:28px;margin-bottom:16px}.hero .lbl{font-size:11px;letter-spacing:.18em;color:#D6C39A;font-weight:700}.hero h1{color:#fff;font-size:30px;margin:12px 0 8px;line-height:1.15}.hero p{color:rgba(255,255,255,.75);margin:0}.nav{position:fixed;left:10px;right:10px;bottom:calc(8px + env(safe-area-inset-bottom));height:60px;background:rgba(255,255,255,.96);backdrop-filter:blur(10px);border:1px solid var(--line);border-radius:20px;display:flex;z-index:30;box-shadow:0 8px 24px rgba(0,0,0,.12);padding:4px;gap:2px}.nav a{flex:1;color:#6B7280;text-decoration:none;display:flex;flex-direction:column;align-items:center;justify-content:center;font-size:10px;font-weight:600;border-radius:14px;white-space:nowrap}.nav a.active{color:var(--navy);background:#EEF2FF}.row{display:flex;justify-content:space-between;gap:12px;padding:12px 2px;border-bottom:1px solid var(--line2)}table{width:100%;border-collapse:collapse;font-size:13px}th,td{padding:11px 10px;border-bottom:1px solid var(--line2);text-align:left}th{font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--muted)}td b{color:var(--navy)}.num{text-align:right;white-space:nowrap}.pill{display:inline-flex;align-items:center;background:#EEF2FF;color:#3730A3;padding:6px 12px;border-radius:999px;font-size:11px;font-weight:700;border:1px solid #C7D2FE;max-width:100%;line-height:1.3}.pill.pwani,.pill.java,.pill.scj{background:#FEF2F2;color:#991B1B;border-color:#FECACA}.pill.higchem{background:#EFF6FF;color:#1E40AF;border-color:#BFDBFE}.mcard{background:var(--card);border:1px solid var(--line);border-radius:20px;padding:0;margin-bottom:16px;overflow:hidden;box-shadow:0 2px 10px rgba(15,42,68,.07)}.mhead{display:flex;gap:14px;align-items:flex-start;padding:16px;background:linear-gradient(180deg,#F8FAFC 0%,#fff 100%)}.mavatar{position:relative;flex-shrink:0}.mavatarCircle{width:56px;height:56px;border-radius:999px;background:var(--navy);color:#fff;display:flex;align-items:center;justify-content:center;font-weight:800;font-size:19px}.mavatarBadge{position:absolute;right:-4px;bottom:-4px;width:24px;height:24px;border-radius:999px;background:#fff;border:1px solid #E5E7EB;display:flex;align-items:center;justify-content:center;overflow:hidden}.mavatarBadge img{width:20px;height:20px;object-fit:cover}.minfo{flex:1;min-width:0}.mname{font-family:Fraunces,Georgia,serif;font-size:20px;font-weight:600;color:var(--navy);line-height:1.25;word-break:break-word}.memail{font-size:13px;color:var(--muted);margin-top:3px;word-break:break-all;line-height:1.4}.mchips{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}.mstatus{display:inline-flex;align-items:center;gap:6px;background:#ECFDF5;color:#065F46;border:1px solid #A7F3D0;padding:5px 10px;border-radius:999px;font-size:11px;font-weight:700}.mstatus i{width:7px;height:7px;border-radius:999px;background:#10B981;display:block}.mdetails{display:grid;grid-template-columns:1fr 1fr;gap:0;border-top:1px solid var(--line2)}.mdetail{padding:13px 18px;border-bottom:1px solid var(--line2)}.mdetail:nth-child(odd){border-right:1px solid var(--line2)}.mdetail span{display:block;font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);font-weight:700;margin-bottom:4px}.mdetail b{font-size:14px;color:var(--ink);word-break:break-word;line-height:1.4}.mdetail.full{grid-column:1/-1}.popup{position:fixed;inset:0;background:rgba(17,24,39,.45);display:none;align-items:flex-end;justify-content:center;z-index:99}.popup.show{display:flex}.pop{background:var(--card);color:var(--ink);width:100%;max-width:520px;border-radius:16px 16px 0 0;padding:20px;max-height:86vh;overflow:auto}.notifItem{padding:13px 0;border-bottom:1px solid var(--line2);cursor:pointer}.drawerOverlay{position:fixed;inset:0;background:rgba(17,24,39,.45);display:none;z-index:98}.drawerOverlay.show{display:block}.drawer{position:fixed;top:0;left:0;bottom:0;width:320px;max-width:86vw;background:#fff;z-index:99;transform:translateX(-105%);transition:transform .28s;overflow-y:auto;padding:0 0 20px}.drawer.show{transform:translateX(0)}.dhead{padding:20px;border-bottom:1px solid var(--line)}.dprofile{display:flex;gap:12px;align-items:center}.davatar{width:52px;height:52px;border-radius:999px;background:var(--navy);color:#fff;display:flex;align-items:center;justify-content:center;font-weight:700}.dstats{display:flex;gap:10px;margin-top:14px}.dstat{flex:1;background:var(--bg);border:1px solid var(--line);border-radius:10px;padding:10px}.dstat b{font-size:17px;color:var(--navy)}.dstat span{font-size:11px;color:var(--muted);display:block}.dlink{color:#1F2937;text-decoration:none;display:flex;padding:13px 20px;font-size:15px;font-weight:600}.dlink:hover{background:#F9FAFB}.dlink small{margin-left:auto;color:var(--muted2)}.dsec{padding:16px 20px 6px;font-size:11px;letter-spacing:.14em;color:var(--muted);font-weight:700}.modeBtn{flex:1;background:#fff;border:1px solid var(--line);border-radius:10px;padding:10px 4px;cursor:pointer;font-weight:600}.modeBtn.active{background:var(--navy);color:#fff}.distRow{display:flex;align-items:center;gap:10px;padding:11px 2px;border-bottom:1px solid var(--line2)}.distLogo{width:32px;height:32px;border-radius:999px;object-fit:cover;border:1px solid var(--line);background:#fff;flex-shrink:0;display:flex;align-items:center;justify-content:center;font-weight:800;font-size:12px;color:var(--navy)}.distName{flex:1;min-width:0;font-weight:600;font-size:14px}.distBar{height:6px;background:#EEF2F6;border-radius:999px;overflow:hidden;margin-top:5px}.distBar i{display:block;height:100%;background:linear-gradient(90deg,#0F2A44,#B9975B);border-radius:999px}.distCount{font-weight:700;font-size:14px;color:var(--navy);white-space:nowrap}.benefitGrid{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:12px}.benefit{border:1px solid var(--line);border-radius:14px;padding:12px;background:#F8FAFC}.benefit b{font-size:15px;color:var(--navy);display:block}.benefit span{font-size:12px;color:var(--muted)}.stackBtns{display:flex;gap:10px;flex-wrap:wrap;margin-top:14px}.stackBtns .btn2{flex:1;min-width:140px}body.dark{--bg:#0B1220;--card:#111A2E;--ink:#F1F5F9;--muted:#94A3B8;--muted2:#64748B;--line:#1E293B;--line2:#1E293B;--navy:#FFFFFF}body.dark .top,body.dark .toplinks,body.dark .nav,body.dark .drawer{background:#0F172A}body.dark h1,body.dark h2,body.dark h3,body.dark .top b{color:#fff}body.dark .toplinks a{color:#CBD5E1}body.dark td b{color:#fff}body.dark .pill{background:#1E293B;color:#E2E8F0;border-color:#334155}body.dark .pill.pwani,body.dark .pill.java,body.dark .pill.scj{background:#450A0A;color:#FECACA;border-color:#7F1D1D}body.dark .pill.higchem{background:#1E3A8A;color:#BFDBFE;border-color:#1D4ED8}body.dark .input{background:#0B1220;border-color:#334155;color:#fff}body.dark .pop{background:#111A2E;color:#fff}body.dark .dlink{color:#E2E8F0}body.dark .mhead{background:linear-gradient(180deg,#1E293B 0%,#111A2E 100%)}body.dark .mname{color:#fff}body.dark .mstatus{background:#064E3B;color:#A7F3D0;border-color:#065F46}body.dark .iconbtn{background:#1E293B;border-color:#334155;color:#fff}body.dark .benefit{background:#1E293B}body.dark .distBar{background:#1E293B}@media(max-width:640px){.grid{grid-template-columns:1fr}.hero h1{font-size:30px}.mname{font-size:19px}}@media(max-width:420px){.stackBtns .btn2{flex:1 1 100%}}.toplinks{flex-wrap:nowrap!important;overflow-x:auto!important;white-space:nowrap!important;gap:18px!important}.toplinks a{flex-shrink:0!important;white-space:nowrap!important}.page{padding-bottom:180px!important}.page>div:last-child{margin-bottom:110px!important}.hero{padding-bottom:28px!important}.nav{bottom:calc(8px + env(safe-area-inset-bottom))!important;background:rgba(255,255,255,.96)!important}@media (prefers-color-scheme: dark){
total_members = 294
BF = 250000
retained = 250000
to_share = BF - retained
}</style></head><body><div class="drawerOverlay" id="drawerOverlay" onclick="closeDrawer()"></div><div class="drawer" id="drawer"><div class="dhead"><div style="display:flex;justify-content:space-between"><span style="font-size:11px;letter-spacing:.16em;color:var(--muted);font-weight:700">F.I.G BRANDS · WELFARE</span><button onclick="closeDrawer()" style="background:#F3F4F6;border:1px solid var(--line);border-radius:999px;width:30px;height:30px;cursor:pointer">✕</button></div><div class="dprofile" style="margin-top:16px"><div class="davatar" id="drawerAvatar">--</div><div><div style="font-weight:700;font-size:17px" id="drawerName">My Account</div><div style="font-size:13px;color:var(--muted)" id="drawerEmail">Please login</div><span id="drawerRoleBadge" style="display:inline-block;margin-top:6px;background:#ECFDF5;color:#065F46;border:1px solid #A7F3D0;padding:3px 8px;border-radius:999px;font-size:11px;font-weight:600">Member</span></div></div><div class="dstats adminOnly" id="drawerStats"><div class="dstat"><b id="drawerMembers">-</b><span>Members</span></div><div class="dstat"><b id="drawerProjects">-</b><span>Projects</span></div><div class="dstat"><b>KES 605,759</b><span>To Share</span></div></div></div><a href="/" class="dlink">Overview <small>›</small></a><a href="/members" class="dlink">Members <small>›</small></a><a href="/community" class="dlink">Community Chat <small>›</small></a><a href="/register" class="dlink adminOnly">Register Member <small>›</small></a><a href="/shareout" class="dlink adminOnly">Share-Out <small>›</small></a><a href="/breakdown2" class="dlink adminOnly">History <small>›</small></a><a href="/terms" class="dlink">Terms &amp; Policies <small>›</small></a><div class="dsec">APPEARANCE</div><div style="display:flex;gap:8px;padding:0 20px"><button class="modeBtn" id="modeLight" onclick="setMode('light')">Light</button><button class="modeBtn" id="modeDark" onclick="setMode('dark')">Dark</button><button class="modeBtn" id="modeSystem" onclick="setMode('system')">System</button></div><div class="dsec">NOTIFICATIONS &amp; SETTINGS</div><a href="/admin" class="dlink adminOnly">Admin / Settings <small>›</small></a><a href="#" onclick="closeDrawer();openSupport();return false" class="dlink">Help Centre <small>›</small></a><a href="/admin" class="dlink adminOnly">Admin / Settings <small>›</small></a><div class="dsec">ACCOUNT</div><a href="#" onclick="figLogout();return false" class="dlink" style="color:#B42318">Logout <small>›</small></a><div style="padding:16px 20px;color:var(--muted);font-size:12px">F.I.G BRANDS Welfare · v113<br>Support: +254 707 780 807</div></div><div class="top"><button class="logo" onclick="openDrawer()">FIG</button><div><b>F.I.G BRANDS</b><small>Welfare System</small></div><div style="margin-left:auto;display:flex;gap:8px;align-items:center"><button class="iconbtn" id="modeToggle" onclick="toggleMode()">◐</button><button class="iconbtn" onclick="openBell()">○<span class="bellBadge" id="bellBadge">0</span></button></div></div><div class="toplinks"><a href="/">Overview</a><a href="/members">Members</a><a href="/community">Community</a><a href='/friends'>Friends</a><a href="/register" class="adminOnly">Register</a><a href="/shareout" class="adminOnly">Share-Out</a><a href="/breakdown2" class="adminOnly">History</a><a href="/terms">Terms &amp; Policies</a><a href="/admin" class="adminOnly">Admin</a></div><div class="page">'''+body+'''</div><div class="popup" id="bellPopup" onclick="if(event.target===this)closeBell()"><div class="pop"><div style="display:flex;justify-content:space-between"><b>Notifications</b><button onclick="closeBell()" style="background:#F3F4F6;border:1px solid var(--line);border-radius:999px;width:32px;height:32px">✕</button></div><div id="notifList"></div><button class="btn" onclick="markRead()" style="margin-top:12px">Mark all as read</button></div></div><div class="popup" id="supportPopup" onclick="if(event.target===this)closeSupport()"><div class="pop"><div style="display:flex;justify-content:space-between"><b>Contact Support</b><button onclick="closeSupport()" style="background:#F3F4F6;border:1px solid var(--line);border-radius:999px;width:32px;height:32px">✕</button></div><p><a href="https://wa.me/254707780807" target="_blank">WhatsApp 0707 780 807</a> · <a href="mailto:info@figbrands.co.ke">info@figbrands.co.ke</a></p><label>Your name</label><input class="input" id="supName"><div style="margin-top:12px"><label>Message</label><textarea id="supMsg" class="input" style="height:96px;padding-top:10px"></textarea></div><button class="btn" onclick="sendSupport()" style="margin-top:14px">Send Message</button><p id="supStatus"></p></div></div><nav class="nav"><a href="/" class="active">Home</a><a href="/members">Members</a><a href="/community">Community</a><a href="/shareout" class="adminOnly">Share-Out</a><a href="/terms">Terms</a><a href="/register" class="adminOnly">Add</a></nav><script>function esc(s){return String(s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;')}function applyRoleUI(){var role=localStorage.getItem('fig_role')||'Member';var name=localStorage.getItem('fig_name')||'My Account';var email=localStorage.getItem('fig_email')||'';var isAdmin=(role=='Admin');document.querySelectorAll('.adminOnly').forEach(function(e){e.style.display=isAdmin?'':'none'});var dn=document.getElementById('drawerName');if(dn)dn.textContent=name;var de=document.getElementById('drawerEmail');if(de)de.textContent=(isAdmin?'Chairman · ':'Member · ')+email;var rb=document.getElementById('drawerRoleBadge');if(rb)rb.textContent=isAdmin?'Active Admin':'Member';var ini=name.split(' ').map(function(w){return w[0]}).join('').slice(0,2).toUpperCase();var av=document.getElementById('drawerAvatar');if(av)av.textContent=ini||'--';var ta=document.getElementById('topAvatar');if(ta)ta.textContent=ini||'--';if(isAdmin)loadDrawerCounts()}function applyMode(){var m=localStorage.getItem('fig_mode')||'system';var dark=(m=='dark')||(m=='system'&&window.matchMedia&&window.matchMedia('(prefers-color-scheme: dark)').matches);document.body.classList.toggle('dark',dark);var t=document.getElementById('modeToggle');if(t)t.textContent=dark?'○':'◐';['Light','Dark','System'].forEach(function(k){var b=document.getElementById('mode'+k);if(b)b.classList.toggle('active',m==k.toLowerCase())})}function setMode(m){localStorage.setItem('fig_mode',m);applyMode()}function toggleMode(){setMode(document.body.classList.contains('dark')?'light':'dark')}function openDrawer(){document.getElementById('drawer').classList.add('show');document.getElementById('drawerOverlay').classList.add('show');applyRoleUI()}function closeDrawer(){document.getElementById('drawer').classList.remove('show');document.getElementById('drawerOverlay').classList.remove('show')}async function loadDrawerCounts(){try{let r=await fetch('/api/stats');let d=await r.json();document.getElementById('drawerMembers').textContent=d.total_members;document.getElementById('drawerProjects').textContent=d.projects_total}catch(e){}}async function updateBell(){try{let r=await fetch('/api/notifications');let d=await r.json();let b=document.getElementById('bellBadge');let db=document.getElementById('drawerBell');if(!b) return;if(d.unread>0){b.textContent=d.unread>99?'99+':d.unread;b.classList.add('show');if(db){db.textContent=d.unread;db.style.display='inline-block'}}else{b.classList.remove('show');if(db)db.style.display='none'}}catch(e){}}async function openBell(){document.getElementById('bellPopup').classList.add('show');let r=await fetch('/api/notifications');let d=await r.json();let h='';d.notifications.forEach(n=>{let tgt=(n.target||'/').replace(/'/g,"");h+='<div class="notifItem" onclick="tapNotif('+n.id+',\\''+esc(tgt)+'\\')"><b>'+esc(n.title)+'</b><div style="color:var(--muted)">'+esc(n.msg)+'</div><div style="font-size:11px;color:var(--muted2)">'+esc(n.created)+' · Tap to open →</div></div>'});document.getElementById('notifList').innerHTML=h||'No notifications';updateBell()}function closeBell(){document.getElementById('bellPopup').classList.remove('show')}async function tapNotif(id,t){await fetch('/api/notifications/'+id+'/read',{method:'POST'});location.href=t||'/'}async function markRead(){await fetch('/api/notifications/read',{method:'POST'});updateBell();closeBell()}function openSupport(){document.getElementById('supportPopup').classList.add('show')}function closeSupport(){document.getElementById('supportPopup').classList.remove('show')}async function sendSupport(){let r=await fetch('/api/support',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:document.getElementById('supName').value,msg:document.getElementById('supMsg').value})});let j=await r.json();document.getElementById('supStatus').textContent=j.message}applyRoleUI();applyMode();updateBell();setInterval(updateBell,30000);if(window.matchMedia)window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change',function(){if((localStorage.getItem('fig_mode')||'system')=='system')applyMode()});</script></body></html>''')

@app.route("/terms")
def terms_page():
 body='''<div class="eyebrow">Welfare Clauses · 2026</div><h1>Terms &amp; Policies</h1><div class="card"><h2>Death Benefits</h2><table><tr><th>Beneficiary</th><th>Benefit</th></tr><tr><td><b>Member</b></td><td><b>KES 100,000</b></td></tr><tr><td><b>Spouse</b></td><td><b>KES 50,000</b></td></tr><tr><td><b>Child</b></td><td><b>KES 40,000</b></td></tr><tr><td><b>Parents</b></td><td><b>KES 40,000</b></td></tr></table><div class="row"><span>Spouse</span><b>Must be registered</b></div><div class="row"><span>Child</span><b>Birth certificate required</b></div><div class="row"><span>Parents</span><b>Birth certificate + parent ID required</b></div><div class="row"><span>No biological parents</span><b>May nominate one guardian</b></div></div><div class="card"><h2>Loss of Earning</h2><p>After 10 days unable to work due to injury at work: 50% of basic pay, max KES 20,000, paid end of month.</p></div><div class="card"><h2>Contribution: KES 300 Monthly</h2><p>Deducted from monthly pay.</p></div><div class="card"><h2>Management</h2><p>Committee elected by all members. Every project must have at least one member on board.</p></div><div class="card"><h2>Disbursement</h2><div class="row"><span>Death</span><b>Within 2 days on death notification</b></div><div class="row"><span>Incapacitation</span><b>End of month</b></div></div><div class="card"><h2>Year-End: Min Balance KES 250,000</h2><p>Above that shared only among current active members, per contribution share. FIG Year-End 30 Nov. Audited accounts in FACES group by 20 Dec.</p></div><div class="card"><h2>Accountable Leadership</h2><div class="row"><span><b>Marlon K. Ang&apos;undu</b><div style="color:#6B7280">Chairman · FIG</div></span><b>+254 707 780 807</b></div><div class="row"><span><b>Mary Ngotah</b><div style="color:#6B7280">GCB</div></span><b>0719 203 286</b></div><div class="row"><span><b>Celestine Ouko</b><div style="color:#6B7280">SC Johnsons</div></span><b>0725 543 224</b></div><div class="row"><span><b>Irene Wamuyu</b><div style="color:#6B7280">Nairobi Java</div></span><b>0719 606 834</b></div></div>'''
 return shell("Terms",body)
@app.route("/policies")

def policies_page(): return redirect("/terms")
@app.route("/breakdown")        
def breakdown_page(): return redirect("/breakdown2")
@app.route("/")
@app.route("/breakdown2")
def index():
    data, tc, tm, rate = calc_shares()
    total_members = len(data)
    BF = 250000
    retained = 250000
    to_share = BF - retained
    per_member = to_share / total_members if total_members else 0
    body = ""
    body += "<div style='background:#0F2A44;color:white;padding:20px;border-radius:16px'><div style='font-size:22px;font-weight:800;margin-top:8px'>Welcome, Family</div><div style='font-size:13px;opacity:0.8;margin-top:4px'>Here is your fund at a glance.</div></div>"
    body += "<div style='background:white;border:1px solid #E5E7EB;border-radius:16px;padding:20px;margin-top:12px'><div style='font-size:12px;letter-spacing:1px;color:#6B7280;font-weight:700'>FUND BALANCE</div><div style='font-size:32px;font-weight:800;color:#0F2A44;margin-top:6px'>KES " + format(BF) + "</div><div style='font-size:13px;color:#6B7280;margin-top:4px'>Total contributions &nbsp;·&nbsp; " + str(total_members) + " members</div></div>"
    body += "<div style='display:flex;gap:10px;margin-top:12px'><div style='flex:1;background:white;border:1px solid #E5E7EB;border-radius:14px;padding:14px'><div style='font-size:11px;color:#6B7280;font-weight:700'>TO SHARE</div><div style='font-size:16px;font-weight:800;color:#16A34A;margin-top:4px'>KES " + format(to_share) + "</div></div><div style='flex:1;background:white;border:1px solid #E5E7EB;border-radius:14px;padding:14px'><div style='font-size:11px;color:#6B7280;font-weight:700'>PROJECTS</div><div style='font-size:16px;font-weight:800;color:#0F2A44;margin-top:4px'>12</div></div></div>"
    body += "<div style='background:#F8FAFC;border:1px solid #E5E7EB;border-radius:14px;padding:14px;margin-top:12px;font-size:13px;color:#334155'>Retained for operations: <b>KES " + format(retained) + "</b> &nbsp;·&nbsp; Balance to share: <b>KES " + format(to_share) + "</b></div>"
    return shell("Overview", body)
@app.route("/community")
def community_page():
 body='''<div class="eyebrow">F.I.G Brands · Together</div><h1>Community Chat</h1><p style="color:#6B7280">Post, repost, share, save. Be kind — no insults, no politics.</p><div class="card"><div style="display:flex;gap:12px"><div class="avatar" id="comAvatar">--</div><div style="flex:1"><div id="comName" style="font-weight:700"></div><div id="comProj" style="font-size:12px;color:#6B7280"></div></div></div><textarea id="comMsg" class="input" style="height:90px;padding:12px;margin-top:12px" placeholder="What's on your mind? Share with the family..."></textarea><div id="mediaPreview" style="margin-top:10px"></div><div style="display:flex;gap:8px;margin-top:10px;flex-wrap:wrap;align-items:center"><label class="btn2" style="background:#F3F4F6;color:#111827;cursor:pointer">📷 Photo <input type="file" id="comImg" accept="image/*" style="display:none" onchange="handleMedia(event,'image')"></label><label class="btn2" style="background:#F3F4F6;color:#111827;cursor:pointer">🎬 Video <input type="file" id="comVid" accept="video/*" style="display:none" onchange="handleMedia(event,'video')"></label><button class="btn2" onclick="postMsg()">Post to Community</button></div><div class="stackBtns"><button class="btn2 gold" onclick="loadCom('mine')">My Posts</button><button class="btn2 gold" onclick="loadCom('saved')">🔖 Saved</button><button class="btn2" onclick="loadCom('all')" style="background:#F3F4F6;color:#111827">All Posts</button></div><p id="comStatus"></p></div><div id="comFeed"></div><script>let comFilter='all';let comMedia='';let comMediaType='';function comInit(){let n=localStorage.getItem('fig_name')||'Member';document.getElementById('comName').textContent=n;document.getElementById('comAvatar').textContent=n.split(' ').map(w=>w[0]).join('').slice(0,2).toUpperCase();document.getElementById('comProj').textContent=localStorage.getItem('fig_email')||''}function handleMedia(e,type){let f=e.target.files[0];if(!f)return;let max=type=='video'?12*1024*1024:4*1024*1024;if(f.size>max){alert(type=='video'?'Video too big, max 12MB':'Photo too big, max 4MB');return}let r=new FileReader();r.onload=function(ev){comMedia=ev.target.result;comMediaType=type;document.getElementById('mediaPreview').innerHTML=type=='video'?'<video src="'+comMedia+'" controls style="width:100%;border-radius:12px;max-height:240px"></video><button onclick="clearMedia()" style="border:0;background:none;color:#B42318;cursor:pointer">✕ Remove video</button>':'<img src="'+comMedia+'" style="width:100%;border-radius:12px;max-height:240px;object-fit:cover"><button onclick="clearMedia()" style="border:0;background:none;color:#B42318;cursor:pointer">✕ Remove photo</button>'};r.readAsDataURL(f)}function clearMedia(){comMedia='';comMediaType='';document.getElementById('mediaPreview').innerHTML='';document.getElementById('comImg').value='';document.getElementById('comVid').value=''}function mediaHtml(p){if(!p.media_data)return '';if(p.media_type=='video')return '<video src="'+p.media_data+'" controls playsinline style="width:100%;border-radius:12px;max-height:320px;margin-top:8px"></video>';return '<img src="'+p.media_data+'" style="width:100%;border-radius:12px;max-height:320px;object-fit:cover;margin-top:8px">'}async function loadCom(f){comFilter=f||comFilter;let r=await fetch('/api/community?filter='+comFilter+'&email='+encodeURIComponent(localStorage.getItem('fig_email')||''));let d=await r.json();let h='';d.posts.forEach(p=>{let liked=p.liked?'❤️':'🤍';let saved=p.bookmarked?'🔖 Saved':'🔖 Save';let delBtn=(localStorage.getItem('fig_role')=='Admin'||p.author_email==localStorage.getItem('fig_email'))?'<button onclick="delPost('+p.id+')" style="border:0;background:none;color:#B42318;cursor:pointer;font-size:12px">Delete</button>':'';let repostBadge=p.repost_of?'<div style="background:#FFFBEB;border:1px solid #FDE68A;padding:8px 12px;border-radius:10px;font-size:13px;margin:0 18px 10px">🔁 Reposted from <b>'+(p.repost_name||'Member')+'</b><div style="color:#6B7280">'+(p.repost_msg||'')+'</div></div>':'';let coms=(p.comments||[]).map(c=>'<div style="display:flex;gap:8px;padding:8px 0;border-top:1px solid #F3F4F6"><b style="font-size:13px">'+c.author_name+'</b><span style="font-size:13px">'+c.msg+'</span></div>').join('');h+='<div class="mcard"><div class="mhead"><div class="mavatar"><div class="mavatarCircle">'+p.author_name.split(' ').map(w=>w[0]).join('').slice(0,2).toUpperCase()+'</div></div><div class="minfo"><div class="mname" style="font-size:17px">'+p.author_name+'</div><div class="memail">'+p.project+' · '+p.created+'</div></div>'+delBtn+'</div>'+repostBadge+'<div style="padding:0 18px 12px;font-size:15px;line-height:1.6">'+p.msg+mediaHtml(p)+'</div><div style="display:flex;gap:10px;padding:10px 18px;border-top:1px solid #F3F4F6;flex-wrap:wrap"><button onclick="likePost('+p.id+')" style="border:0;background:none;cursor:pointer;font-weight:600">'+liked+' '+p.likes+'</button><button onclick="document.getElementById(\\'c'+p.id+'\\').focus()" style="border:0;background:none;cursor:pointer;font-weight:600">💬 '+p.comments.length+'</button><button onclick="repostPost('+p.id+')" style="border:0;background:none;cursor:pointer;font-weight:600">🔁 '+p.reposts+' Repost</button><button onclick="sharePost('+p.id+',\\''+p.author_name.replace(/'/g,"")+'\\')" style="border:0;background:none;cursor:pointer;font-weight:600">↗️ Share</button><button onclick="bookmarkPost('+p.id+')" style="border:0;background:none;cursor:pointer;font-weight:600">'+saved+'</button></div><div style="padding:0 18px 14px"><div>'+coms+'</div><div style="display:flex;gap:8px;margin-top:8px"><input class="input" id="c'+p.id+'" placeholder="Write a reply..." style="height:40px"><button class="btn2" onclick="commentPost('+p.id+')">Reply</button></div></div></div>'});document.getElementById('comFeed').innerHTML=h||'<div class="card">No posts yet. Be the first to say hello 👋</div>'}async function postMsg(){let m=document.getElementById('comMsg').value.trim();if(!m&&!comMedia){document.getElementById('comStatus').textContent='Write something or add photo/video';return}let r=await fetch('/api/community',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:localStorage.getItem('fig_name'),email:localStorage.getItem('fig_email'),msg:m,media_type:comMediaType,media_data:comMedia})});let j=await r.json();document.getElementById('comStatus').textContent=j.message||j.error;if(r.ok){document.getElementById('comMsg').value='';clearMedia();loadCom('all')}}async function likePost(id){await fetch('/api/community/'+id+'/like',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:localStorage.getItem('fig_email')})});loadCom()}async function bookmarkPost(id){let r=await fetch('/api/community/'+id+'/bookmark',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:localStorage.getItem('fig_email')})});let j=await r.json();document.getElementById('comStatus').textContent=j.message||'';loadCom()}async function commentPost(id){let m=document.getElementById('c'+id).value.trim();if(!m)return;await fetch('/api/community/'+id+'/comment',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:localStorage.getItem('fig_name'),email:localStorage.getItem('fig_email'),msg:m})});loadCom()}async function repostPost(id){let c=prompt('Add your comment on this repost (optional):');if(c===null)return;let r=await fetch('/api/community/'+id+'/repost',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:localStorage.getItem('fig_name'),email:localStorage.getItem('fig_email'),msg:c||'Reposted'})});let j=await r.json();alert(j.message||j.error);loadCom('all')}async function sharePost(id,author){let url=location.origin+'/community';let text='F.I.G Brands Community — Post by '+author+': '+url;if(navigator.share){try{await navigator.share({title:'F.I.G Brands Community',text:text,url:url});return}catch(e){}}try{await navigator.clipboard.writeText(text);alert('Link copied! Paste it on WhatsApp ✅')}catch(e){let w='https://wa.me/?text='+encodeURIComponent(text);window.open(w,'_blank')}}async function delPost(id){if(!confirm('Delete this post?'))return;await fetch('/api/community/'+id+'?key='''+ADMIN_KEY+'''&email='+encodeURIComponent(localStorage.getItem('fig_email')||''),{method:'DELETE'});loadCom()}comInit();loadCom('all');setInterval(()=>loadCom(),20000);</script>'''
 return shell("Community",body)
def download_shareout():
    shares,tc,tm,rate=calc_shares()
    from openpyxl import Workbook
    from openpyxl.styles import Font,PatternFill,Alignment
    wb=Workbook()
    ws=wb.active
    ws.title="Share-Out"
    ws.append(["#","Staff No","Full Names","Date Joined","Months","Contribution","Transaction Fee","Share Out"])
    for c in ws[1]:
        c.font=Font(bold=True,color="FFFFFF")
        c.fill=PatternFill("solid",fgColor="0F2A44")
        c.alignment=Alignment(horizontal="center",vertical="center")
    for i,x in enumerate(shares,1):
        fee=100
        net=round(x["share"]-fee,2)
        ws.append([i,x["staff_no"],x["full_names"],x["month_joined"],x["months"],round(x["contribution"],2),fee,net])
    for col,w in zip("ABCDEFGHI",[6,14,30,16,12,16,16,16,16]):
        ws.column_dimensions[col].width=w
    out=io.BytesIO()
    wb.save(out)
    out.seek(0)
    return send_file(out,mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",as_attachment=True,download_name="shareout.xlsx")
LOGIN_HTML = """
<!DOCTYPE html>
<html><head><meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{font-family:Arial;background:#f0f2f5;display:flex;justify-content:center;padding-top:80px;margin:0}
.box{background:#fff;padding:30px;border-radius:16px;width:320px;box-shadow:0 4px 20px rgba(0,0,0,0.1);text-align:center}
input{width:100%;padding:12px;border:1px solid #ddd;border-radius:999px;margin:12px 0;box-sizing:border-box}
button{width:100%;padding:12px;background:#2563eb;color:#fff;border:0;border-radius:999px;font-weight:bold;cursor:pointer}
.err{color:red;font-size:13px}
/* Dark mode table fix */
body.dark table td, body.dark-mode table td, .dark table td {
  background: #1F2937 !important;
  color: #F3F4F6 !important;
}
body.dark table tr:nth-child(even) td, body.dark-mode table tr:nth-child(even) td, .dark table tr:nth-child(even) td {
  background: #111827 !important;
}
body.dark table th, body.dark-mode table th, .dark table th {
  background: #0F2A44 !important;
  color: white !important;
}/* Dark mode table fix - all selectors */
html.dark table td, body.dark table td, body.dark-mode table td, [data-theme="dark"] table td,
html.dark table td *, body.dark table td *, body.dark-mode table td *, [data-theme="dark"] table td * {
  color: #111827 !important;
}
@media (prefers-color-scheme: dark) {
  table td, table td * {
    color: #111827 !important;
  }
}
</style></head>
<body><div class="box">
<h2>LONMA</h2>
<p>Enter your Staff Number to continue</p>
{% if error %}<div class="err">{{ error }}</div>{% endif %}
<form method="post">
<input name="staff_number" placeholder="Staff Number" required>
<button>Confirm & Login</button>
</form>
</div></body></html>
"""

COMMUNITY_HTML = """
<!DOCTYPE html>
<html><head><meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{font-family:Arial;background:#f0f2f5;margin:0}
.top{background:#fff;padding:12px 16px;display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #ddd;position:sticky;top:0}
.wrap{max-width:600px;margin:0 auto;padding:12px}
.card{background:#fff;border-radius:16px;padding:16px;margin-bottom:12px}
textarea{width:100%;border:0;outline:0;font-size:16px;resize:none;box-sizing:border-box}
.postbtn{background:#2563eb;color:#fff;border:0;padding:10px 20px;border-radius:999px;font-weight:bold;float:right;cursor:pointer}
.post{border-top:1px solid #eee;padding:12px 0}
.name{font-weight:bold}
.req{display:flex;justify-content:space-between;align-items:center;padding:10px 0;border-top:1px solid #eee}
.small{padding:8px 14px;border-radius:999px;border:0;font-weight:bold;cursor:pointer}
.accept{background:#2563eb;color:#fff}
a{color:#2563eb;text-decoration:none;font-weight:bold}
</style></head>
<body>
<div class="top"><b>Community</b><span>Hi {{ me['name'] }} | <a href="/my-data">My Data</a> | <a href="/logout">Logout</a></span></div>
<div class="wrap">
<div class="card">
<form method="post" action="/post">
<textarea name="text" rows="3" placeholder="What's happening?" required></textarea>
<button class="postbtn">Post</button><div style="clear:both"></div>
</form>
</div>
{% if requests %}
<div class="card"><h3>Friend Requests</h3>
{% for r in requests %}
<div class="req"><span>{{ r['name'] }}</span>
<form method="post" action="/friend-accept/{{ r['id'] }}"><button class="small accept">Accept</button></form>
</div>
{% endfor %}
</div>
{% endif %}
<div class="card"><h3>Timeline</h3>
{% for p in posts %}
<div class="post"><div class="name">{{ p['name'] }}</div><div>{{ p['text'] }}</div>
{% if p['user_id'] != me['id'] %}
<form method="post" action="/friend-request/{{ p['user_id'] }}"><button class="small" style="background:#eef2ff;margin-top:6px">Request Friend</button></form>
{% endif %}
</div>
{% else %}
<div>No posts yet. Be the first to post.</div>
{% endfor %}
</div>
</div></body></html>
"""

MYDATA_HTML = """
<!DOCTYPE html>
<html><head><meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{font-family:Arial;background:#f0f2f5;margin:0;padding:16px}
.card{background:#fff;max-width:500px;margin:20px auto;padding:24px;border-radius:16px}
.row{display:flex;justify-content:space-between;padding:12px 0;border-bottom:1px solid #eee}
a{color:#2563eb;text-decoration:none;font-weight:bold}
</style></head>
<body><div class="card">
<a href="/community">Back to Community</a>
<h2>My Data</h2>
<div class="row"><span>Name</span><b>{{ me['name'] }}</b></div>
<div class="row"><span>Staff Number</span><b>{{ me['staff_number'] }}</b></div>
<div class="row"><span>Member ID</span><b>{{ me['id'] }}</b></div>
</div></body></html>
"""

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        staff = request.form.get("staff_number", "").strip()
        con = get_db()
        row = con.execute("SELECT * FROM users WHERE staff_no=?", (staff,)).fetchone()
        con.close()
        if row:
            session["staff_number"] = staff
            session["user_id"] = row["id"]
            session["name"] = row["name"]
            return redirect("/community")
        return render_template_string(LOGIN_HTML, error="Staff number not found")
    return render_template_string(LOGIN_HTML, error="")

@app.route("/community")
def community():
    if "staff_number" not in session:
        return redirect("/login")
    con = db()
    me = con.execute("SELECT * FROM members WHERE staff_number=?", (session["staff_number"],)).fetchone()
    posts = con.execute("SELECT posts.*, members.name FROM posts JOIN members ON members.id=posts.user_id ORDER BY posts.id DESC LIMIT 50").fetchall()
    requests = con.execute("SELECT friend_requests.*, members.name FROM friend_requests JOIN members ON members.id=friend_requests.from_id WHERE friend_requests.to_id=? AND friend_requests.status='pending'", (session["user_id"],)).fetchall()
    con.close()
    return render_template_string(COMMUNITY_HTML, me=me, posts=posts, requests=requests)

@app.route("/my-data")
def my_data():
    if "staff_number" not in session:
        return redirect("/login")
    con = db()
    me = con.execute("SELECT * FROM members WHERE staff_number=?", (session["staff_number"],)).fetchone()
    con.close()
    return render_template_string(MYDATA_HTML, me=me)

@app.route("/post", methods=["POST"])
def post():
    if "staff_number" not in session:
        return redirect("/login")
    text = request.form.get("text", "").strip()
    if text:
        con = db()
        con.execute("INSERT INTO posts (user_id, text) VALUES (?, ?)", (session["user_id"], text))
        con.commit()
        con.close()
    return redirect("/community")

@app.route("/friend-request/<int:to_id>", methods=["POST"])
def friend_request(to_id):
    if "staff_number" not in session:
        return redirect("/login")
    con = db()
    exists = con.execute("SELECT * FROM friend_requests WHERE from_id=? AND to_id=?", (session["user_id"], to_id)).fetchone()
    if not exists and to_id != session["user_id"]:
        con.execute("INSERT INTO friend_requests (from_id, to_id, status) VALUES (?, ?, 'pending')", (session["user_id"], to_id))
        con.commit()
    con.close()
    return redirect("/community")

@app.route("/friend-accept/<int:req_id>", methods=["POST"])
def friend_accept(req_id):
    if "staff_number" not in session:
        return redirect("/login")
    con = db()
    r = con.execute("SELECT * FROM friend_requests WHERE id=? AND to_id=?", (req_id, session["user_id"])).fetchone()
    if r:
        con.execute("UPDATE friend_requests SET status='accepted' WHERE id=?", (req_id,))
        con.execute("INSERT INTO friends (user_id, friend_id) VALUES (?, ?)", (r["from_id"], r["to_id"]))
        con.execute("INSERT INTO friends (user_id, friend_id) VALUES (?, ?)", (r["to_id"], r["from_id"]))
        con.commit()
    con.close()
    return redirect("/community")

def register():
    STYLE = """<style>
    .auth-wrap{max-width:420px;margin:32px auto;padding:28px;background:#fff;border-radius:16px;box-shadow:0 10px 30px rgba(0,0,0,.12);font-family:system-ui}
    .auth-wrap h2{margin:0 0 4px;font-size:24px;color:#0f2040}
    .auth-wrap p.sub{color:#667085;margin:0 0 18px;font-size:14px}
    .auth-wrap label{font-size:13px;font-weight:600;color:#344054;display:block;margin:14px 0 6px}
    .auth-wrap input{width:100%;padding:12px 14px;border:1px solid #d0d5dd;border-radius:10px;font-size:15px;box-sizing:border-box}
    .auth-wrap input:focus{outline:none;border-color:#0f2040}
    .btn-primary{width:100%;padding:13px;border:0;border-radius:10px;background:#0f2040;color:#fff;font-size:16px;font-weight:700;margin-top:18px;cursor:pointer}
    .btn-google{width:100%;padding:12px;border:1px solid #d0d5dd;border-radius:10px;background:#fff;font-size:15px;font-weight:600;cursor:pointer;display:flex;align-items:center;justify-content:center;gap:10px;margin-top:12px}
    .divider{display:flex;align-items:center;gap:12px;color:#98a2b3;font-size:13px;margin:18px 0}
    .divider:before,.divider:after{content:"";flex:1;height:1px;background:#eaecf0}
    .auth-wrap .foot{text-align:center;margin-top:16px;font-size:14px}
    .auth-wrap .foot a{color:#0f2040;font-weight:700}
    </style>"""
   
    FORM = """<div class="auth-wrap">
    <h2>Create your account</h2><p class="sub">Join F.I.G Brands Welfare System</p>
    <a href="/auth/google"><button type="button" class="btn-google"><img src="https://www.google.com/favicon.ico" width="18"> Continue with Google</button></a>
    <div class="divider">or with email</div>
    <form method="post">
    <label>Full Name</label><input name="full_name" placeholder="e.g. Mary Atieno" required>
    <label>Email</label><input name="email" type="email" placeholder="you@example.com" required>
    <label>Password</label><input name="password" type="password" placeholder="Min. 6 characters" required>
    <button class="btn-primary">Create Account</button>
    </form>
    <p class="foot">Already have an account? <a href="/login">Log in</a></p></div>"""
    if request.method == "POST":
        d = request.form or request.get_json(silent=True) or {}
        full_name = (d.get("full_name") or "").strip()
        email = (d.get("email") or "").strip().lower()
        pw = d.get("password") or ""
        if not full_name or not email or not pw:
            return shell("Register", STYLE + '<div class="auth-wrap"><p style="color:red">Fill all fields.</p></div>' + FORM)
        try:
            c = get_db()
            c.execute("INSERT INTO users (full_name, email, password, role) VALUES (?,?,?,?)", (full_name, email, generate_password_hash(pw), "Member"))
            c.commit(); c.close()
        except Exception as e:
            return shell("Register", STYLE + f'<div class="auth-wrap"><p style="color:red">Email already exists.</p></div>' + FORM)
        return redirect('/login')
        d=request.form or request.get_json(silent=True) or {}
        email=(d.get("email") or "").strip().lower(); pw=d.get("password") or ""
        c=get_db(); u=c.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone(); c.close()
        if u and check_password_hash(u["password"], pw):
            return jsonify({"ok": True, "name": u["full_names"], "email": u["email"], "role": u["role"] or "Member"})
        return jsonify({"ok": False, "error": "Invalid login"}), 401
    body='''<div class="eyebrow">Welcome Back</div><h1>Login</h1><div class="card"><label>Email</label><input class="input" id="email" value="marlonkikuyu@gmail.com"><div style="margin-top:12px"><label>Password</label><input class="input" id="pw" type="password" value="admin123"></div><button class="btn" onclick="doLogin()" style="margin-top:16px">Login</button><p id="st"></p><p style="color:#6B7280;font-size:13px">Admin: marlonkikuyu@gmail.com / admin123</p></div><script>async function doLogin(){let r=await fetch('/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:document.getElementById('email').value,password:document.getElementById('pw').value})});let j=await r.json();if(j.ok){localStorage.setItem('fig_user',j.email);localStorage.setItem('fig_name',j.name);localStorage.setItem('fig_email',j.email);localStorage.setItem('fig_role',j.role);location.href='/'}else{document.getElementById('st').textContent=j.error}}</script>'''
    return shell("Login", body)
@app.route("/admin")
def admin_page():
    body='''<div class="eyebrow">Admin</div><h1>Admin / Settings</h1><div class="card"><p>BF: 855,759 | Reserve: 250,000 | To Share: 605,759</p><div style="display:flex;gap:10px;flex-wrap:wrap"><a class="btn2" href="/download/excel">Download Excel</a><a class="btn2 gold" href="/download/shareout">Download Share-Out</a><a class="btn2" href="/register" style="background:#F3F4F6;color:#111827">Add Member</a></div></div><div class="card"><h2>Add Notification</h2><input class="input" id="nTitle" placeholder="Title"><input class="input" id="nMsg" placeholder="Message" style="margin-top:10px"><button class="btn" onclick="addN()" style="margin-top:12px">Send Notification</button><p id="nSt"></p></div><script>async function addN(){let r=await fetch('/api/notifications',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({title:document.getElementById('nTitle').value,msg:document.getElementById('nMsg').value})});let j=await r.json();document.getElementById('nSt').textContent=j.message}</script>'''
    return shell("Admin", body)
@app.route("/api/stats")
def api_stats():
    c=get_db(); rows=c.execute("SELECT project, COUNT(*) as cnt FROM users GROUP BY project").fetchall(); total=c.execute("SELECT COUNT(*) as cnt FROM users").fetchone()["cnt"]; c.close()
    bd={r["project"]: r["cnt"] for r in rows}
    return jsonify({"total_members": total, "projects_total": len(bd), "projects_breakdown": bd})
@app.route("/api/members")
def api_members():
    shares, tc, tm, rate = calc_shares()
    return jsonify({"members": shares, "total_members": len(shares), "projects_total": len(set(x["project"] for x in shares))})
@app.route("/api/shareout")
def api_shareout():
    shares, tc, tm, rate = calc_shares()
    return jsonify({"per_month_rate": rate, "total_months": tm, "total_contributions": tc, "total_shares": sum(x["share"] for x in shares), "members": len(shares)})
@app.route("/api/community", methods=["GET","POST"])
def api_community():
    c=get_db()
    if request.method=="POST":
        d=request.get_json(force=True)
        import datetime as _dt
        c.execute("INSERT INTO community_posts (author_name, author_email, project, msg, created, media_type, media_data) VALUES (?,?,?,?,?,?,?)", (d.get("name") or "Member", d.get("email") or "", "", d.get("msg") or "", _dt.datetime.now().strftime("%d %b %Y %H:%M"), d.get("media_type") or "", d.get("media_data") or ""))
        c.commit(); c.close(); return jsonify({"message": "Posted"})
    filt=request.args.get("filter","all"); email=request.args.get("email","")
    rows=c.execute("SELECT * FROM community_posts ORDER BY id DESC LIMIT 100").fetchall()
    posts=[]
    for p in rows:
        likes=c.execute("SELECT COUNT(*) as n FROM community_likes WHERE post_id=?", (p["id"],)).fetchone()["n"]
        reposts=c.execute("SELECT COUNT(*) as n FROM community_posts WHERE repost_of=?", (str(p["id"]),)).fetchone()["n"]
        liked=bool(c.execute("SELECT id FROM community_likes WHERE post_id=? AND email=?", (p["id"], email)).fetchone()) if email else False
        bm=bool(c.execute("SELECT id FROM community_bookmarks WHERE post_id=? AND email=?", (p["id"], email)).fetchone()) if email else False
        coms=[dict(x) for x in c.execute("SELECT * FROM community_comments WHERE post_id=? ORDER BY id ASC", (p["id"],)).fetchall()]
        d=dict(p); d["likes"]=likes; d["reposts"]=reposts; d["liked"]=liked; d["bookmarked"]=bm; d["comments"]=coms
        d["repost_name"]=""; d["repost_msg"]=""
        if p["repost_of"]:
            orig=c.execute("SELECT * FROM community_posts WHERE id=?", (p["repost_of"],)).fetchone()
            if orig: d["repost_name"]=orig["author_name"]; d["repost_msg"]=orig["msg"]
        posts.append(d)
    if filt=="mine": posts=[x for x in posts if x["author_email"]==email]
    if filt=="saved":
        ids=[r["post_id"] for r in c.execute("SELECT post_id FROM community_bookmarks WHERE email=?", (email,)).fetchall()]
        posts=[x for x in posts if x["id"] in ids]
    c.close(); return jsonify({"posts": posts})
@app.route("/api/community/<int:pid>/like", methods=["POST"])
def api_like(pid):
    c=get_db()
    ex=c.execute("SELECT id FROM community_likes WHERE post_id=? AND email=?", (pid, email)).fetchone()
    if ex: c.execute("DELETE FROM community_likes WHERE id=?", (ex["id"],)); msg="Unliked"
    else: c.execute("INSERT INTO community_likes (post_id,email) VALUES (?,?)", (pid, email)); msg="Liked"
    c.commit(); c.close(); return jsonify({"message": msg})
@app.route("/api/community/<int:pid>/bookmark", methods=["POST"])
def api_bookmark(pid):
    d=request.get_json(force=True) or {}; email=d.get("email") or ""
    c=get_db()
    ex=c.execute("SELECT id FROM community_bookmarks WHERE post_id=? AND email=?", (pid, email)).fetchone()
    if ex: c.execute("DELETE FROM community_bookmarks WHERE id=?", (ex["id"],)); msg="Removed from saved"
    else: c.execute("INSERT INTO community_bookmarks (post_id,email) VALUES (?,?)", (pid, email)); msg="Saved"
    c.commit(); c.close(); return jsonify({"message": msg})
@app.route("/api/community/<int:pid>/comment", methods=["POST"])
def api_comment(pid):
    d=request.get_json(force=True) or {}
    import datetime as _dt
    c=get_db(); c.execute("INSERT INTO community_comments (post_id, author_name, author_email, msg, created) VALUES (?,?,?,?,?)", (pid, d.get("name") or "Member", d.get("email") or "", d.get("msg") or "", _dt.datetime.now().strftime("%d %b %Y %H:%M")))
    c.commit(); c.close(); return jsonify({"message": "Reply posted"})
@app.route("/api/community/<int:pid>/repost", methods=["POST"])
def api_repost(pid):
    d=request.get_json(force=True) or {}
    import datetime as _dt
    c=get_db(); orig=c.execute("SELECT * FROM community_posts WHERE id=?", (pid,)).fetchone()
    if not orig: c.close(); return jsonify({"error": "Not found"}), 404
    c.execute("INSERT INTO community_posts (author_name, author_email, project, msg, created, repost_of) VALUES (?,?,?,?,?,?)", (d.get("name") or "Member", d.get("email") or "", "", d.get("msg") or "Reposted", _dt.datetime.now().strftime("%d %b %Y %H:%M"), str(pid)))
    c.commit(); c.close(); return jsonify({"message": "Reposted"})
@app.route("/api/community/<int:pid>", methods=["DELETE"])
def api_del_post(pid):
    key=request.args.get("key",""); email=request.args.get("email","")
    if key!=ADMIN_KEY and email.lower()!=ADMIN_EMAIL: return jsonify({"error": "Not allowed"}), 403
    c=get_db(); c.execute("DELETE FROM community_posts WHERE id=?", (pid,)); c.execute("DELETE FROM community_comments WHERE post_id=?", (pid,)); c.commit(); c.close()
    return jsonify({"message": "Deleted"})
@app.route("/api/notifications", methods=["GET","POST"])
def api_notif():
    c=get_db()
    if request.method=="POST":
        d=request.get_json(force=True) or {}
        import datetime as _dt
        c.execute("INSERT INTO notifications (title, msg, created, target, is_read) VALUES (?,?,?,?,?)", (d.get("title") or "F.I.G", d.get("msg") or "", _dt.datetime.now().strftime("%d %b %Y %H:%M"), d.get("target") or "/", 0))
        c.commit(); c.close(); return jsonify({"message": "Notification sent"})
    rows=[dict(x) for x in c.execute("SELECT * FROM notifications ORDER BY id DESC LIMIT 50").fetchall()]
    unread=c.execute("SELECT COUNT(*) as n FROM notifications WHERE is_read=0").fetchone()["n"]; c.close()
    return jsonify({"notifications": rows, "unread": unread})
@app.route("/api/notifications/<int:nid>/read", methods=["POST"])
def api_notif_read(nid):
    c=get_db(); c.execute("UPDATE notifications SET is_read=1 WHERE id=?", (nid,)); c.commit(); c.close(); return jsonify({"ok": True})
@app.route("/api/notifications/read", methods=["POST"])
def api_notif_read_all():
    c=get_db(); c.execute("UPDATE notifications SET is_read=1"); c.commit(); c.close(); return jsonify({"ok": True})
@app.route("/api/support", methods=["POST"])
def api_support():
    d=request.get_json(force=True) or {}
    import datetime as _dt
    c=get_db(); c.execute("INSERT INTO support_msgs (name, msg, created) VALUES (?,?,?)", (d.get("name") or "", d.get("msg") or "", _dt.datetime.now().strftime("%d %b %Y %H:%M")))
    c.commit(); c.close(); return jsonify({"message": "Message sent. We will reply on WhatsApp 0707 780 807"})
@app.route("/download/excel")
def download_excel():
    shares, tc, tm, rate = calc_shares()
    from openpyxl import Workbook
    wb=Workbook(); ws=wb.active; ws.title="Members"; ws.append(["Staff No","Full Names","Project","Email","Date Joined","Months","Contribution","Share"])
    for x in shares: ws.append([x["staff_no"], x["full_names"], x["project"], x["email"], x["month_joined"], x["months"], x["contribution"], round(x["share"],2)])
    out=io.BytesIO(); wb.save(out); out.seek(0)
    return send_file(out, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", as_attachment=True, download_name="FIG_Members.xlsx")
@app.route("/health")
def health(): return jsonify({"ok": True, "version": "v113-fixed"})
@app.route("/fix_antonia")
def fix_antonia():
    con = get_db()
    con.execute("UPDATE users SET month_joined='June 2026' WHERE project='Antonia'")
    con.commit()
    con.close()
@app.route("/friends", methods=["GET", "POST"])
def friends():
    c=get_db();c.execute("CREATE TABLE IF NOT EXISTS friends(id INTEGER PRIMARY KEY, me TEXT, friend TEXT, status TEXT)");msg="";me=request.args.get("staff_no") or request.form.get("staff_no") or ""
    f=(request.form.get("friend") or "").strip()
    if f and f!=me:
            ex=c.execute("SELECT id FROM friends WHERE me=? AND friend=?", (me,f)).fetchone()
            msg="Friend request sent." if not ex else "Already added."
            c.execute("INSERT INTO friends(me,friend,status) VALUES(?,?,?)", (me,f,"pending")) if not ex else None
            c.commit() if not ex else None
    users=c.execute("SELECT staff_no, full_names FROM users WHERE staff_no!=? ORDER BY full_names", (me,)).fetchall();mine=c.execute("SELECT friend FROM friends WHERE me=?", (me,)).fetchall();mine=[m['friend'] for m in mine]
    def av(n):
        p=[x[0] for x in n.split() if x][:2];return "".join(p).upper()
    cards="".join([f"<div style='background:#fff;border-radius:18px;padding:14px;border:1px solid #e0e7ff;box-shadow:0 4px 14px rgba(37,99,235,.12);margin:10px 0;display:flex;align-items:center;gap:12px;box-shadow:0 1px 4px rgba(0,0,0,.08)'><a href='/profile/{u['staff_no']}?staff_no={me}' style='text-decoration:none'><div style='width:52px;height:52px;border-radius:50%;background:linear-gradient(135deg,#2563eb,#7c3aed,#ec4899);color:#fff;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:18px'>{av(u['full_names'])}</div></a><div style='flex:1'><a href='/profile/{u['staff_no']}?staff_no={me}' style='text-decoration:none;color:#111;font-weight:700'>{u['full_names']}</a><div style='color:#666;font-size:13px'>{u['staff_no']} • View Profile</div></div>" + ("<span style='color:green;font-weight:700'>Added ✓</span>" if u['staff_no'] in mine else f"<form method='post' style='margin:0'><input type='hidden' name='staff_no' value='{me}'><input type='hidden' name='friend' value='{u['staff_no']}'><button style='background:linear-gradient(135deg,#2563eb,#7c3aed,#ec4899);color:#fff;border:0;padding:8px 14px;border-radius:20px;font-weight:700'>Add Friend</button></form>") + "</div>" for u in users])
    return "<div style='max-width:600px;margin:auto;padding:14px;font-family:sans-serif;background:linear-gradient(180deg,#dbeafe,#e0e7ff,#f8fafc);min-height:100vh'><h2 style='margin:4px 0'>Friends - All Members</h2><p style='color:green;font-weight:700'>"+msg+"</p><p style='color:#666;font-size:13px'>Logged in as: "+me+"</p>"+cards+"<a href='/shareout' style='display:block;text-align:center;margin:16px;color:#2563eb(135deg,#2563eb,#7c3aed,#ec4899)'>← Back</a></div>"
@app.route("/profile/<staff_no>")
def profile2(staff_no): c=get_db(); u=c.execute("SELECT * FROM users WHERE staff_no=?", (staff_no,)).fetchone(); return "Member not found <a href='/members'>Back</a>" if not u else f"<div style='max-width:600px;margin:auto;padding:14px'><h2>{u['full_names']} - {u['staff_no']}</h2><p>{u['email'] if 'email' in u.keys() else ''}</p><p>{u['phone'] if 'phone' in u.keys() else ''}</p><p>{u['department'] if 'department' in u.keys() else ''}</p><p><a href='/members'>Back</a></p></div>"
@app.route("/members-old", methods=["GET", "POST"])
def members():
    return "old"
# --- FRIENDS INTERACTIVE - Search + Filter + Popup + Instant Add ---
@app.after_request
def friends_interactive(response):
    try:
        if request.path == '/friends' and response.content_type.startswith('text/html'):
            html = response.get_data(as_text=True)
            js = """
<script>
(function(){
  if(document.getElementById('fr-search')) return;
  var h2 = document.querySelector('h2');
  if(!h2) return;
  var bar = document.createElement('div');
  bar.innerHTML = `<div style="display:flex;gap:8px;flex-wrap:wrap;margin:10px 0">
    <input id="fr-search" placeholder="🔍 Search friends..." style="flex:1;padding:10px;border-radius:20px;border:1px solid #ddd;min-width:180px">
    <button data-f="all" class="fr-btn" style="padding:8px 14px;border-radius:20px;border:0;background:#1877f2;color:#fff">All</button>
    <button data-f="friends" class="fr-btn" style="padding:8px 14px;border-radius:20px;border:1px solid #ddd;background:#fff">My Friends</button>
    <button data-f="req" class="fr-btn" style="padding:8px 14px;border-radius:20px;border:1px solid #ddd;background:#fff">Requests</button>
  </div><div id="fr-count" style="font-size:13px;color:#666"></div>`;
  h2.after(bar);

  var cards=[...document.querySelectorAll('div')].filter(d=>d.innerText && d.innerText.includes('Member ID') && ![...d.querySelectorAll('div')].some(x=>x!==d && x.innerText && x.innerText.includes('Member ID')));
cards.forEach(c=>{c.dataset.name=c.innerText.replace(/\s+/g,' ').trim();c.dataset.status='friends';});

  cards.forEach(c=>{
    var name = c.innerText.split('\\n')[0].trim();
    c.dataset.name = name;
    c.style.cursor='pointer';
    c.dataset.status = c.innerText.includes('Requested')||c.innerText.includes('Already') ? 'friends' : 'all';
    // 3. Tap profile popup
    c.addEventListener('click', function(e){
      if(e.target.innerText && e.target.innerText.includes('Add Friend')) return;
      var m=document.getElementById('fr-modal');
      if(!m){ m=document.createElement('div'); m.id='fr-modal'; m.style.cssText='position:fixed;inset:0;background:rgba(0,0,0,.5);display:flex;align-items:center;justify-content:center;z-index:9999'; m.innerHTML=`<div style="background:#fff;padding:20px;border-radius:16px;width:90%;max-width:320px;text-align:center"><div style="width:80px;height:80px;border-radius:50%;background:#1877f2;color:#fff;display:flex;align-items:center;justify-content:center;font-size:32px;margin:0 auto" id="fr-av"></div><h3 id="fr-name" style="margin:12px 0 4px"></h3><p style="color:#666;font-size:13px">Member of </p><button onclick="document.getElementById('fr-modal').remove()" style="padding:10px 20px;border-radius:20px;border:0;background:#1877f2;color:#fff;width:100%">Close</button></div>`; document.body.appendChild(m); }
      document.getElementById('fr-name').innerText=name;
      document.getElementById('fr-av').innerText=name.charAt(0);
    });
    // 2. Instant Add
    var btn = Array.from(c.querySelectorAll('a,button')).find(b=>b.innerText.includes('Add Friend'));
    if(btn){
      btn.addEventListener('click', function(e){
        e.preventDefault(); e.stopPropagation();
        btn.innerText='Requested ✓'; btn.style.background='#e7f3ff'; btn.style.color='#1877f2';
        c.dataset.status='req';
        fetch(btn.href||'/friends/add?friend='+encodeURIComponent(name)).catch(()=>{});
      });
    }
  });

  function apply(){
    var q=(document.getElementById('fr-search').value||'').toLowerCase();
    var f=document.querySelector('.fr-btn.active')?.dataset.f || 'all';
    var shown=0;
    cards.forEach(c=>{
      var okName=c.dataset.name.toLowerCase().includes(q);
      var okF = f==='all' || (f==='friends' && c.dataset.status==='friends') || (f==='req' && c.dataset.status==='req');
      // My Friends: for now show all that are not requested, Requests shows requested
      if(f==='friends') okF = c.dataset.status!=='req';
      c.style.display=(okName&&okF)?'':'none';
      if(okName&&okF) shown++;
    });
    document.getElementById('fr-count').innerText=shown+' members shown';
  }
  document.getElementById('fr-search').addEventListener('input',apply);
  document.querySelectorAll('.fr-btn').forEach(b=>b.addEventListener('click',()=>{
    document.querySelectorAll('.fr-btn').forEach(x=>{x.classList.remove('active');x.style.background='#fff';x.style.color='#000'});
    b.classList.add('active'); b.style.background='#1877f2'; b.style.color='#fff'; apply();
  }));
  document.querySelector('.fr-btn').classList.add('active');
  apply();
})();
</script>
"""
            if '</body>' in html:
                html = html.replace('</body>', js + '</body>')
            else:
                html = html + js
            response.set_data(html)
    except Exception as e:
        print("friends_interactive error", e)
    return response
# --- TOP LOGOS - INSIDE PAGE ---
@app.after_request
def top_logos2(response):
    try:
        if response.content_type.startswith('text/html'):
            html = response.get_data(as_text=True)
            js = """
<script>
(function(){
  if(document.getElementById('top-logos-bar')) return;
  var h2 = document.querySelector('h2');
  if(!h2) return;
  var bar = document.createElement('div');
  bar.id='top-logos-bar';
  bar.style.cssText='display:flex;justify-content:space-between;align-items:center;padding:6px 0 10px';
 bar.innerHTML = "<div style='text-align:center;font-weight:800;font-size:14px'><br><span style='font-weight:400;font-size:11px;color:#666'>FIG BRANDS</span></div>";
  h2.before(bar);
})();
</script>
"""
            if '</body>' in html:
                html = html.replace('</body>', js + '</body>')
            else:
                html = html + js
            response.set_data(html)
    except Exception as e:
        print("top logos2 error", e)
    return response

@app.route('/logo.png')
def serve_logo():
    return send_file('logo.png', mimetype='image/png') if os.path.exists('logo.png') else ("", 404)
def serve_fig():
    return send_file('fig.png', mimetype='image/png') if os.path.exists('fig.png') else ("", 404)
 # MEMBER LOGIN
@app.route("/login")
def member_login_page():
    html = """<!DOCTYPE html><html><head><meta name='viewport' content='width=device-width,initial-scale=1'><title>Member Login - LONMA</title></head><body style='font-family:sans-serif;background:#f8fafc;padding:20px'><div style='max-width:400px;margin:40px auto;background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:20px'><h3>Member Login</h3><label>Email</label><br><input id='email' style='width:100%;height:38px;margin:6px 0 12px;padding:0 10px'><br><label>Password</label><br><input id='pass' type='password' style='width:100%;height:38px;margin:6px 0;padding:0 10px'><br><button onclick='login()' style='width:100%;height:38px;background:#0f172a;color:#fff;border:none;border-radius:8px;margin-top:12px'>Login</button><p id='msg' style='color:red;font-size:12px;text-align:center'></p><p style='font-size:12px;text-align:center;color:#64748b'>Admin? <a href='/admin'>Login here</a></p></div><script>async function login(){let e=document.getElementById('email').value;let p=document.getElementById('pass').value;let r=await fetch('/api/member/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:e,password:p})});let j=await r.json();if(r.ok){location.href='/member/dashboard?key='+j.key;}else{document.getElementById('msg').textContent=j.error;}}</script></body></html>"""
    return render_template_string(html)

@app.route("/member/dashboard")
def member_dashboard():
    key = request.args.get("key")
    conn = get_db()
    try:
                    user = conn.execute("SELECT id,staff_no,full_names,project,month_year_joined,email,phone,role FROM users WHERE api_key=?", (key,)).fetchone()
                    if not user:
                        return redirect("/login")
                    u = dict(user)
                    html = f"""<!DOCTYPE html><html><head><meta name='viewport' content='width=device-width,initial-scale=1'><title>My Page - LONMA</title></head><body style='font-family:sans-serif;background:#f8fafc;padding:20px'><div style='max-width:500px;margin:20px auto;background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:20px'><h3>Welcome, {u['full_names']}</h3><p style='color:#64748b;font-size:13px'>Staff No: <b>{u['staff_no']}</b> | Project: <b>{u['project']}</b></p><p style='font-size:13px'>Joined: {u['month_year_joined'] or ''}<br>Email: {u['email']}<br>Phone: {u['phone'] or ''}<br>Role: {u['role'] or 'Member'}</p><a href='/members' style='display:block;text-align:center;background:#0f172a;color:#fff;padding:10px;border-radius:8px;text-decoration:none;margin-top:16px'>View All Members</a><a href='/login' style='display:block;text-align:center;padding:10px;color:#dc2626;text-decoration:none'>Logout</a></div></body></html>"""
                    return render_template_string(html)
    finally:
        conn.close()

@app.route("/api/member/login", methods=["POST"])
def member_login_api():
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"error": "Invalid"}), 400
    conn = get_db()
    try:
        user = conn.execute("SELECT password,api_key,role FROM users WHERE email=?", (data.get("email"),)).fetchone()
        if not user or not check_password_hash(user["password"], data.get("password","")):
            return jsonify({"error": "Invalid credentials - check email / password"}), 401
        return jsonify({"key": user["api_key"], "role": user["role"]})
    finally:
        conn.close()
     # CREATE ACCOUNT - PUBLIC
@app.route("/create-account")
def create_account_page():
    html = """<!DOCTYPE html><html><head><meta name='viewport' content='width=device-width,initial-scale=1'><title>Create Account - F.I.G BRANDS</title></head><body style='font-family:sans-serif;background:#f8fafc;padding:20px'><div style='max-width:420px;margin:30px auto;background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:20px'><h2>Create Account</h2><p style='font-size:13px;color:#64748b'>Join F.I.G BRANDS Welfare System</p><label>Full Names *</label><br><input id='full_names' style='width:100%;height:38px;margin:6px 0 10px;padding:0 10px'><br><label>Email *</label><br><input id='email' style='width:100%;height:38px;margin:6px 0 10px;padding:0 10px'><br><label>Phone</label><br><input id='phone' style='width:100%;height:38px;margin:6px 0 10px;padding:0 10px'><br><label>Staff No</label><br><input id='staff_no' placeholder='e.g. FIG/001' style='width:100%;height:38px;margin:6px 0 10px;padding:0 10px'><br><label>Project</label><br><input id='project' placeholder='e.g. Pwani, Java House' style='width:100%;height:38px;margin:6px 0 10px;padding:0 10px'><br><label>Password *</label><br><input id='password' type='password' style='width:100%;height:38px;margin:6px 0;padding:0 10px'><br><button onclick='doCreate()' style='width:100%;height:40px;background:#0f2a4a;color:#fff;border:none;border-radius:8px;margin-top:14px'>Create Account</button><p id='msg' style='font-size:12px;text-align:center'></p><p style='font-size:13px;text-align:center'>Already have account? <a href='/login'>Login</a></p></div><script>async function doCreate(){let d={full_names:document.getElementById('full_names').value,email:document.getElementById('email').value,phone:document.getElementById('phone').value,staff_no:document.getElementById('staff_no').value,project:document.getElementById('project').value,password:document.getElementById('password').value};let r=await fetch('/api/create-account',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)});let j=await r.json();let m=document.getElementById('msg');m.textContent=j.error||j.message;m.style.color=r.ok?'green':'red';if(r.ok)setTimeout(()=>location.href='/login',800);}</script></body></html>"""
@app.route("/members")
def members_page():
    data, tc, tm, rate = calc_shares()
    q = (request.args.get("q", "") or "").strip()
    ql = q.lower()
    proj = (request.args.get("project", "All") or "All").strip()
    all_data = list(data)
    projects = sorted({(d["project"] or "").strip() for d in all_data if (d["project"] or "").strip()})
    from collections import Counter
    counts = Counter([(d["project"] or "").strip() for d in all_data])
    total = len(all_data)
    if proj != "All" and not ql:
        pn = norm_project(proj).lower()
        data = [d for d in data if norm_project(d["project"]).lower() == pn]
    if ql:
        data = [d for d in data if ql in (d["full_names"] or "").lower() or ql in (d["staff_no"] or "").lower() or ql in (d["project"] or "").lower()]
    opts = "<option value='All'" + (" selected" if proj == "All" else "") + ">All Projects (" + str(total) + ")</option>"
    for p in projects:
        sel = " selected" if p == proj else ""
        opts += "<option value='" + p + "'" + sel + ">" + p + " (" + str(counts[p]) + ")</option>"
    safe_q = q.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;")
    form = "<form method='get' action='/members' style='background:#fff;border:1px solid #E5E7EB;border-radius:20px;padding:18px;margin-bottom:14px'>"
    form += "<input type='text' name='q' value=\"" + safe_q + "\" placeholder='Search by name, staff or project' style='width:100%;height:48px;border:1px solid #D1D5DB;border-radius:12px;padding:0 14px;font-size:14px;margin-bottom:12px'>"
    form += "<select name='project' onchange='this.form.submit()' style='width:100%;max-width:280px;height:48px;border:1px solid #111827;border-radius:12px;padding:0 14px;font-size:14px;background:#fff'>" + opts + "</select>"
    form += "<button type='submit' style='display:none'>Search</button></form>"
    head = "<div style='margin-bottom:14px'><div style='font-size:15px;color:#6B7280'>" + str(total) + " members - " + str(0) + " projects</div></div>"
    cards = ""
    for d in data:
        pr = d.get("project") or ""
        nm = d.get("full_names") or d.get("name") or ""
        initial = (nm.strip()[0].upper() if nm.strip() else "M")
        jm = int(str(d.get("month_joined") or d.get("joined") or d.get("join_date") or d.get("date_joined") or d.get("date") or d.get("created") or d.get("created_at") or "").split("-")[1]) if "-" in str(d.get("month_joined") or d.get("joined") or d.get("join_date") or d.get("date_joined") or d.get("date") or d.get("created") or d.get("created_at") or "") else 1
        months_active = 1
        cards += "<div style='background:#fff;border:1px solid #E5E7EB;border-radius:20px;padding:16px;margin-bottom:16px'>"
        cards += "<div style='display:flex;gap:14px;align-items:center'><div style='width:56px;height:56px;border-radius:50%;background:#0f2a44;color:#fff;display:flex;align-items:center;justify-content:center;font-size:24px;font-weight:700;flex-shrink:0'>" + initial + "</div>"
        cards += "<div><div style='font-size:20px;font-weight:800;color:#0f2a44'>" + nm.upper() + "</div><div style='color:#888'>" + str(d.get("staff_no") or d.get("code") or "") + " - " + pr + "</div>"
        cards += "<div style='margin-top:8px'><span style='background:#e6f5ee;color:#1a7a5a;padding:5px 12px;border-radius:20px;font-size:13px'>Active Member</span> <span style='background:#eef0ff;color:#4a4a9a;padding:5px 12px;border-radius:20px;font-size:13px'>" + pr + "</span></div></div></div>"
        cards += "<div style='display:grid;grid-template-columns:1fr 1fr;border-top:1px solid #eee;margin-top:14px'>"
        cards += "<div style='padding:12px 0'><div style='color:#888;font-size:12px'>STAFF NO</div><b>" + str(d.get("staff_no") or d.get("code") or "") + "</b></div>"
        cards += "<div style='padding:12px 0'><div style='color:#888;font-size:12px'>PROJECT</div><b>" + pr + "</b></div>"
        cards += "<div style='padding:12px 0;border-top:1px solid #eee'><div style='color:#888;font-size:12px'>FULL NAMES</div><b>" + nm + "</b></div>"
        cards += "<div style='padding:12px 0;border-top:1px solid #eee'><div style='color:#888;font-size:12px'>SHAREOUT</div><b>KES " + format(d.get("share") or 0, ",.2f") + "</b></div>"
        cards += "<div style='padding:12px 0;border-top:1px solid #eee'><div style='color:#888;font-size:12px'>MONTHS ACTIVE</div><b>" + str(months_active) + " months</b></div>"
        cards += "</div></div>"
    if not data:
        cards = "<div style='background:#fff;border:1px solid #E5E7EB;border-radius:20px;padding:18px'>No members found</div>"
    body = form + head + cards + "<script>var i=document.querySelector('input[name=q]');var s=document.querySelector('select[name=project]');i.addEventListener('input',()=>{if(s && s.value){window.location='/members?q='+encodeURIComponent(i.value);return;}var cs=[...document.querySelectorAll('div')].filter(d=>d.innerText && d.innerText.includes('STAFF NO') && ![...d.querySelectorAll('div')].some(x=>x!==d && x.innerText && x.innerText.includes('STAFF NO')));var q=i.value.toLowerCase();cs.forEach(c=>{c.style.display=c.innerText.toLowerCase().includes(q)?'':'none'})});</script>"
    return shell("Members", body)
@app.route("/shareout")
def shareout_page():
    data, tc, tm, rate = calc_shares()
    data = sorted(data, key=lambda d: d.get("full_names", ""))
    rows = ""
    total_months_all = 0
    months_list = []
    for nd in data: nd["mpesa_number"]=nd["mpesa"]=nd["phone"]=nd["phone_number"]=nd["mpesa_no"]=(MPESA_BY_STAFF_NAME.get(str(nd.get("staff_no") or nd.get("staff") or "").strip()+"|"+" ".join(str(nd.get("full_names") or nd.get("name") or "").lower().split())) or MPESA_BY_STAFF.get(str(nd.get("staff_no") or nd.get("staff") or "").strip()) or MPESA_BY_NAME.get(" ".join(str(nd.get("full_names") or nd.get("name") or "").lower().split())) or "")
    for nd in data:       
        try:
                                                               jd = nd.get("month_joined") or nd.get("joined") or nd.get("join_date") or nd.get("date_joined") or nd.get("created") or nd.get("created_at") or ""; _s = str(jd).lower(); _mm = {"jan":1,"feb":2,"mar":3,"apr":4,"may":5,"jun":6,"jul":7,"aug":8,"sep":9,"oct":10,"nov":11,"dec":12}; _mn = next((v for k,v in _mm.items() if k in _s),0); _ns = "".join(c if c.isdigit() else " " for c in str(jd)).split(); _y4 = [int(n) for n in _ns if len(n)==4]; _y = _y4[0] if _y4 else (2000+int(_ns[-1]) if _ns and len(_ns[-1])==2 else 2026); _m = _mn if _mn else (int(_ns[1]) if len(_ns)>=3 else (int(_ns[0]) if len(_ns)==2 and len(_ns[1])==4 and int(_ns[0])<=12 else 1)); months = ((__import__('datetime').datetime.now().year - _y) * 12 + (__import__('datetime').datetime.now().month - _m)) if jd else 12; months = 12 if months > 12 else 0 if months < 0 else months
        except:
            months = 12
        months_list.append(months)
        total_months_all += months
    tc2 = 0
    for i, nd in enumerate(data):
        months = months_list[i]
        share = round(TO_SHARE * months / total_months_all, 2) if total_months_all else 0
        tc2 += share
        name = nd.get("full_names") or nd.get("name") or ""
        staff = nd.get("staff_no") or nd.get("staff") or ""
        proj = nd.get("project") or nd.get("site") or ""
        jd = nd.get("join_date") or nd.get("joined") or ""
        yr = str(jd)[:4] if jd else ""
        mpesa = nd.get("mpesa") or nd.get("mpesa_number") or nd.get("phone") or nd.get("phone_number") or nd.get("telephone") or nd.get("contact") or ""
        rows += "<tr><td>" + str(name) + "</td><td>" + str(staff) + "</td><td>" + str(proj) + "</td><td>" + str(mpesa) + "</td><td>" + str(jd) + "</td><td>" + str(yr) + "</td><td>" + str(months) + " months</td><td style='text-align:right'>KES " + format(share, ",.2f") + "</td></tr>"
    body = ""
    body += "<h2>Shareout - " + str(len(data)) + " members</h2>"
    body += "<p>BF: KES " + format(BF, ",.2f") + " | Less Retained: KES " + format(RESERVE, ",.2f") + " | Balance to Share: KES " + format(tc2, ",.2f") + "</p>"
    body += "<p><a href='/shareout.csv'>Download CSV</a> | <a href='#' onclick='window.print();return false;'>Print</a></p>"
    body += "<table style='width:100%;border-collapse:collapse;background:#fff;border-radius:12px;overflow:hidden'><tr style='background:#0f2a44;color:#fff'><th style='text-align:left;padding:8px'>Member</th><th style='text-align:left;padding:8px'>Staff No</th><th style='text-align:left;padding:8px'>Project</th><th style='text-align:left;padding:8px'>M-PESA</th><th style='text-align:left;padding:8px'>Join Date</th><th style='text-align:left;padding:8px'>Year</th><th style='text-align:left;padding:8px'>Months</th><th style='text-align:right;padding:8px'>Shareout</th></tr>" + rows + "</table>"
    return shell("Shareout", body)
@app.route("/shareout.csv")
def shareout_csv():
    data, tc, tm, rate = calc_shares()
    data = sorted(data, key=lambda d: d.get("full_names", ""))
    months_list = []
    total_months_all = 0
    for nd in data:
        try:
            jm = int(str(nd.get("month_joined") or nd.get("joined") or nd.get("join_date") or nd.get("date_joined") or 1))
            months = 13 - jm if 1 <= jm <= 12 else 12
        except:
            months = 12
        months_list.append(months)
        total_months_all += months
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Member", "Staff No", "Project", "M-PESA", "Join Date", "Year", "Months", "Shareout"])
    for i, nd in enumerate(data):
        months = months_list[i]
        share = round(TO_SHARE * months / total_months_all, 2) if total_months_all else 0
        name = nd.get("full_names") or nd.get("name") or ""
        staff = nd.get("staff_no") or ""
        proj = nd.get("project") or ""
        jd = nd.get("join_date") or nd.get("date_joined") or nd.get("month_joined") or ""
        jd_clean = str(jd).replace(",", " ").strip()
        ym = re.search(r"(20\d\d)", jd_clean)
        yr = ym.group(1) if ym else ""
        mpesa = nd.get("mpesa") or nd.get("mpesa_number") or nd.get("phone") or ""
        w.writerow([name, staff, proj, mpesa, jd_clean, yr, months, share])
    return Response(out.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=shareout.csv"})
        
def _members_search(*a, **k):
    html = _old_members(*a, **k)
    search = "<input id='msrch' oninput=\"document.querySelectorAll('div').forEach(c=>{if(c.innerText && c.innerText.includes('Staff No')){c.style.display=c.innerText.toLowerCase().includes(this.value.toLowerCase())?'':'none'}})\" placeholder='Search by name, staff or project' style='width:100%;padding:16px 20px;border-radius:16px;border:1px solid #e5e5e5;font-size:16px;background:white;margin-bottom:12px;box-sizing:border-box'>"
    return html.replace('Filter by Project', search + 'Filter by Project', 1)
app.view_functions['members'] = _members_search
