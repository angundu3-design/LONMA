from flask import Flask,request,jsonify,render_template_string,redirect,send_file,session,Response
import sqlite3,os,secrets,io,re,csv
from werkzeug.security import generate_password_hash,check_password_hash
app=Flask(__name__);DB="lonma.db"
MONTHLY_RATE = 300
END_YR = 250000  # 250000 to share + 250000 retained = 250000 fund
# SINGLE SOURCE - Overview + Shareout both use this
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
END_YR = BF - RESERVE  # 519659 - to share
SEED_TXT='''202731|Pwani Oil Products|2025|Angela Nyaguthii Gathege|Philip Gathege|Elizabeth Wanjiru||||||
202863|Pwani Oil Products|2025|Peter Olonde|6600561|0745115734||41572317|67272316||||
202656|Pwani Oil Products|2025|Patrick Sifuna Wanjala||4396984||31939216|151468||||
202679|Pwani Oil Products|2016|Jack Omondi Juma|||||9927L79|3300789|26057L7|9999788|
202680|Pwani Oil Products|2016|Marlon Ang'undu Kikuyu|||1951498||6879175||||
202712|Pwani Oil Products|Nov.2022|Laura Imali|NA|NA|0327707|37982161|112409612||||
202710|Pwani Oil Products|Dec.2020|Edith Kabera|NA|NA|23740423|23965879|10700481|112152616|11250650||
202677|Pwani Oil Products|October.2024|Phoebe Anyango|1014509|2266278|NA|NA|NA|NA|NA|NA|NA
202706|Pwani Oil Products|Aug.2021|Cynthia Awuor|NA|9892352|NA||1231202182||||
202707|Pwani Oil Products|Nov.2021|Maureen Owino|2859205|4313510|28254592|24675501|9927L79|3300789|26057L7|9999788|
202721|Pwani Oil Products|March .2023|Merceline Adhiambo|4026148|13199939|NA|27472316|3271828||||
202705|Pwani Oil Products|Marh 2019|Odiembo Yvonne|NA|8351397|NA|NA|will  give  later||||
202722|Pwani Oil Products|Dec.2023|Linet oduor|2828431|14479498|NA|NA|NA|NA|NA|NA|NA
202746|Pwani Oil Products|Nov.2025|Divyan Dorcas|NA|13603542|NA|NA|||||
202708|Pwani Oil Products|Jan. 2020|Lilian muchuma|NA|261270|||110707451||||
202711|Pwani Oil Products|Sept.2021|John Adiel||1329824|28565804|32190036|||||
292932|Pwani Oil Products|May.2026|Milcah Otiende|8232129|7861021||32624856|4094626||||
280370|Pwani Oil Products|Sept.2026|Lucy Mwende Mbatha|2991561|2965465|NA|NA|0852106551|NA|NA|NA|NA
202697|Pwani Oil Products|Sept.2017|Naomi Mwango Abenga|1658833|NA|NA|22188003|121032026|121622654|112220451||
202696|Pwani Oil Products|2015|Lydiah Nyaanga Osengo|1649626|1637770||10020853|160900879|168706540/19|||
202693|Pwani Oil Products|May.2022|Meggiling Abuga Nyakerario|||8647005|||160900879||
202695|Pwani Oil Products|2022|Gorrety Adhiambo Otieno|9807667|26810228||30257258|2348625|2350080|3743676||
202699|Pwani Oil Products|14/12/2022|Sophia Nyamoita Mokaya|-|6541570||27233755|||||
202751|Pwani Oil Products|02/10/2023|Benjamin Odiwuor Mboya|10596034|20015894||466468971|7893744||||
202730|Pwani Oil Products|4.8.2025|Orwa Diana Atieno|96811362|21136615||36519946|||will provide later||
202694|Pwani Oil Products|02/01/2020|Charles Adika|8837595|11833576|||||||
282000|Pwani Oil Products|01/05/2026|Hyphine chepkoech Mutai|10383876|28240917||26261936|||||
202750|Pwani Oil Products|May.2025|Priscah Anjemo Injili|-|21842168|-|32990585|795787|978435|||
202698|Pwani Oil Products|14/02/2022|Postine Atieno|7921446|8398928||38801320|122318007||||
202744|Pwani Oil Products|01/03/2024|Anthony Manyara Chania|21022712|86260659||923456988|||||
202683|Pwani Oil Products|01/03/2013|Eunice Makona|-|4722288|N/A|210327239|7575163|7575161|7575162||
202700|Pwani Oil Products|01/03/2025|Charles kimutai Kirui|3872261|3872429|N/A|31045698|612112010|N/A|N/A|N/A|N/A
202709|Pwani Oil Products|01/03/2025|Oyoyo Yvonne Bentar|N/A|11801824|N/A|27464418|N/A|N/A|N/A|N/A|N/A
202678|Pwani Oil Products|01/03/2025|Owen Muthee Waithaka|21217575|22555615|N/A|N/A|N/A|N/A|N/A|N/A|N/A
202733|Pwani Oil Products|01/03/2025|Sharon Cherono|N/A|11635405|N/A|N/A|N/A|N/A|N/A|N/A|N/A
202529|Pwani Oil Products|01/03/2025|Alex Shangala|4176764|7956390|N/A|33313078|692102029|691828162|N/A|N/A|N/A
202729|Pwani Oil Products|01/03/2025|ROSE LUMONYA SAIDI|N/A|4252080|N/A|N/A|N/A|N/A|N/A|N/A|N/A
202747|Pwani Oil Products|01/07/2025|BRENDA NELIMA WAFULA|N/A|133101|N/A|N/A|N/A|N/A|N/A|N/A|N/A
202749|Pwani Oil Products|01/03/2025|Celine Nasimiyu Wamalwa|N/A|8784757|NA|28990208|William  Musungu|Moses  Musungu|Bryton Musungu|N/A|N/A
292976|Pwani Oil Products|01/04/2026|Belinda chemtai|N/A|4722288|N/A|N/A|372315084|182018971|N/A|N/A|N/A
202702|Pwani Oil Products|01/05/2025|Betty Akinyi Namamba|Fabians  Namamba|Janet  Atieno|N/A|N/A|N/A|N/A|N/A|N/A|N/A
202723|Pwani Oil Products|01/03/2025|Metrine Cherop Chumo|N/A|N/A|N/A|29934624|411700883|411506469|N/A|N/A|N/A
50516|Pwani Oil Products|01/05/2025|SHEILA ADISA VOLEMI|VOLEMI|TERESIA|HUDSON IMBAYI|22175541|NA|NA|NA|N/A|N/A
202701|Pwani Oil Products|01/03/2025|Everlyne mukoya Stephen|NA|N/A|N/A|23600368|N/A|671767|395330|N/A|N/A
202703|Pwani Oil Products|01/03/2025|Caren Nanjala Chonge|NA|5639451|Later|22086206|364057|6090663|N/A|N/A|N/A
202704|Pwani Oil Products|01/03/2025|Hellen Achieng Onyango|711723882|726994852|N/A|722618476|N/A|N/A|N/A|N/A|N/A
202724|Pwani Oil Products|01/03/2025|BENTA ACHIENG MURUKA|CHRISTOPHER MURUKA|JANE MAGENGA|N/A|28687282|1311214785|21910561|N/A|||
202989|SC Johnson|01/02/2026|Bonface Nzuki|13592548|20001605|||||||
202774|SC Johnson|01/08/2024|Oscar kipkoech Ruto|8715105|25972243|N/A|643055126|604533||||
90117|SC Johnson|01/08/2022|Hilda Esende Lugangi|22499361|22546698|Nil|22499361|330400075|370207832|371929483||
Lena Cherono|SC Johnson|01/10/2026|Lena Cherono|N/A|6013139|6013139||||||
202788|SC Johnson|01/08/2023|Afline Anyango Onyango|N/A|N/A|25083427|N/A|538317|538318|538342|880993|8908622
202786|SC Johnson|01/08/2022|Judith Oweya Lukale|6308832|1232343|||7281845|8355678|||
202784|SC Johnson|01/07/2025|Farida Olesi|N/A|21667279|||4164247||||
Phesial Jaramogi Ooyi|SC Johnson|01/08/2022|Phesial Jaramogi Ooyi|2631938|21217207|N/A|38946763|7493054|3486480|||
201743|SC Johnson|25/04/2026|Zachary Joel Moriasi|N/A|31295653|N/A||||||
202976|SC Johnson|01/02/2026|Winfred mwende john|N/A|8966707|N/A|28782624||261287576|||
202782|SC Johnson|01/12/2025|Victoria wangechi Mugwe|5988617|11032615|||||1512406016||
202775|SC Johnson|01/02/2023|Milka Wawuda Mwang'ombe|N/A|58719|||||||
202780|SC Johnson|2022|Mokua Frankline|23751234|24351022||37120961|||||
202765|SC Johnson|01/08/2025|Hannah Warukira Mwangi|3582703|N/A|||0071503182||||
202977|SC Johnson|26 Jan,2026|Emily Mueni Mutua|N/A|N/A|3545974||212327285|212303274|||
202764|SC Johnson|August,2025|Agnes Wangu Mwangi|9263345|20409743|||201192||||
202769|SC Johnson|01/08/2025|Joshua mwangi iguna|10380353|31107389||511795193|||||
202761|SC Johnson|Apr_25|Hannah wanjiku|N/A|N/A|N/A|N/A|2384950||||
202777|SC Johnson|,Sept 2022|Caroline Kathomi Njebiu|N/A|N/A|||||||
202757|SC Johnson|2024|Fedinand Kafwa|N/A|N/A|||||||
202772|SC Johnson|,Feb 2025|Maureen Njeri|N/A|N/A|||||||
280267|SC Johnson|,July 2026|Patrick Kabiu Waweru|N/A|N/A|||||||
202766|SC Johnson|,April 2025|Veronica Mukolwe|N/A|21000046|N/A|N/A|265075567||||
202789|SC Johnson|,Aug 2022|Celestine Auma Ouko|25837011|8212095||21166739|6658291||||
202790|SC Johnson|,Aug 2024|Cyril Mari|25837011|8212095||21166739|6658291||||
280518|SC Johnson|,Mar 2026|Lena Samuel|N/A|N/A|||||||
292986|SC Johnson|,Mar 2025|Rebbecca Kaunda|N/A|N/A|||||||
202641|Higchem|18/05/2026|Irene Waeni Mwangangi|9638105|12583212|NA|NA|210865865|2616122654|||
202657|Higchem|16/06/2026|Isaac Ombati Rioba|NA|23630642|NA|31939473|371923347||||
202787|Higchem|18/05/2026|Emily Nanjala Wafula||||||||||
202998|Higchem|18/05/2026|Millianna Anyango Sadaka||||||||||
280005|Higchem|18/05/2026|Faith Njeri Kibungi|3121603|3589023|NA|N/A|A8858040||||
280007|Higchem|18/05/2026|Collins Ofula Mabwa|7421158|36301081||37416617|1442312021||||
280008|Higchem|18/05/2026|Wanga Atieno Beryl|||||2633392||||
280009|Higchem|18/05/2026|Nelson Miruka Kiyondi|8578391|21133401|NA|NA|||||
280012|Higchem|18/05/2026|Robert Kariuki Macharia||||||||||
280013|Higchem|18/05/2026|Thomas Felix Mwatu|7808718|BK758118||34661148|||||
280014|Higchem|18/05/2026|Mercy Nabulo Khabala|1431857|9216359|NA|26142738|392118249||||
280078|Higchem|28/05/2026|Joan Anyango Otewa||||||||||
280266|Higchem|08/07/2026|Anna Mbinya Kalia||||||||||
280325|Higchem|19/08/2026|Marion Waheto|||32175829|36914920|||||
280326|Higchem|03/08/2026|Maureen Wanjiru Kiarie|9745295|11241637|||CA001474219||||
280349|Higchem|01/09/2026|Wicklife Okemwa Nyangaresi|1593749|10468950||308049405|4713214||||
Sherine Atieno|Antonia|2025|Sherine Atieno Otieno|N/A|23333405|N/A|N/A|N/A|N/A|N/A|N/A|N/A
280225|Antonia|2026|Stepheny Keziah Wambui Mwangi|10452983|10166506||34439485|1463604|2498854|||
202640|Java House|06/01/2024|Samuel Njeru Njiru|NA|12402044|NA|NA|NA|NA|NA||
202642|Java House|02/01/2023|Eugene Daudi Aura|12684478|22143892|NA|NA|NA|NA|NA||
280226|Java House|22/06/2026|Alice Maina|21154721|5925331|NA|NA|NA|NA|NA||
292965|Java House|05/05/2026|Sylvia Agosa|NA|27589904|NA|NA|NA|NA|NA||
202648|Java House|08/01/2022|Esther Wangari Karanja|NA|2947799|NA|28442445|661711470|131927789|NA||
202649|Java House|08/01/2023|Emily Waithera Njenga|12679084|29681293|NA|31609269|74506389|NA|NA||
280372|Java House|09/09/2026|Joan Ensha Wairimu|7178165|10271736|NA|NA|27163167|NA|NA||
202651|Java House|15/04/2024|Edwin Ondieki Kiyaka|6925315|25820458|NA|36314446|272309733|NA|NA||
202652|Java House|23/11/2023|Gladys Kinuthia|730157|NA|NA|NA|721471|B750670|NA||
280507|Java House|16/09/2026|Purity mukami|NA|21461686|NA|NA|207735072|NA|NA||
202654|Java House|17/05/2025|Samwel Erick Odhiambo|NA|11705391|NA|NA|NA|NA|NA||
202655|Java House|04/01/2025|Felister Gatwiri Muriithi|8601366|21461686|NA|27924521|1752770|NA|NA||
202666|Java House|21/07/2026|Charity Moraa Juma|12696585|NA|NA|NA|NA|NA|NA||
202660|Java House|01/01/2026|Brian Mwenda Njue|NA|11326767|NA|NA|NA|NA|NA||
202661|Java House|11/11/2025|Emmanuel Mike Ochieng|NA|20465576|NA|NA|NA|NA|NA||
202662|Java House|11/11/2025|Caroline Muthoni Mugo|NA|9410131|NA|NA|447404|NA|NA||
202664|Java House|13/03/2026|Jeniffer Wanjira Ndung'u|3081426|NA|NA|NA|4694621|NA|NA||
202670|Java House|06/06/2025|Maureen Gathiru Mwaniki|8949712|9484232|NA|NA|NA|NA|NA||
202671|Java House|01/01/2025|Lilian Adhiambo Randa|NA|NA|22175755|28042042|4363793|6390498|NA||
202673|Java House|05/05/2024|Pauline Wambui Masila|NA|4872231|NA|28587029|6097147|A3489654|NA||
202674|Java House|29/11/2023|Anne Kamonya Mulema|NA|NA|1881637|29867375|9746194|7016764|NA||
202675|Java House|06/06/2025|Daniel Ombui Mayaka|6925939|5825881|NA|29893290|7090003|9105030|NA||
202934|Java House|01/01/2026|Jeff Otieno Maina|NA|NA|33964654|NA|NA|NA|NA||
202935|Java House|01/01/2026|Jedida Njoki Kinyanjui|NA|4244441|NA|NA|NA|NA|NA||
202937|Java House|02/02/2026|Clifton Kelvin Makokha|NA|NA|NA|NA|NA|NA|NA||
202952|Java House|01/01/2026|Collen Elizabeth Ojiambo|NA|NA|NA|NA|7072542|7515539|7135442||
202978|Java House|02/02/2026|Jackline Wanza Muthoka|NA|13796649|NA|NA|NA|NA|NA||
292915|Java House|05/05/2026|Francis Omari|NA|21065823|NA|NA|NA|NA|NA||
202686|Java House|16/04/2025|Evaperpetual Wambui Maina|NA|13542413|NA|NA|NA|NA|NA||
202603|Java House|01/09/2025|Mariam Juma|NA|NA|NA|NA|41335956|260828238|608994032||
280528|Java House|11/01/2026|Hydrick Kipkorir|NA|NA|NA|620201|NA|NA|NA||
Kendy Njeri|Java House|01/11/2026|Kendy Njeri|NA|26001602|NA|NA|NA|NA|NA||
Joseph Chege|Java House|01/11/2026|Joseph Chege|3054830|NA|NA|38220338|NA|NA|NA||
Specioza Matitsa|Java House|01/11/2026|Specioza Matitsa|NA|NA|NA|NA|NA|NA|NA||
202607 Mary ngotah|GCB-MT|1st Dec 2019|Mary ngotah|||6514355  Gideon|5647988  Johnson|5029251  Shantel|821770  Ryan|||
202602Hillary nzive|GCB-MT|19th 2021|Hillary nzive kasiva|mumo|Christabel||33080053|5523041707|552304792|giana sage||
202609 Joan Atieno Odhiambo|GCB-MT|11th 2025|Joan Atieno Odhiambo||Roseline|9007625||710552151||||
202612 purity ndunda|GCB-MT|2025 November|purity ndunda|ndunda|Jemima|20451178|56342190||3820546|||
280322|GCB-MT|01/08/2021|Nelson karani|Patrick|Martha|20035038|35833677|||||
292916|GCB-MT|1st Aug 2026|Grace muthoni chege|Benson|Elizabeth||31744265|3820546 Jayden||||
202606 peter omondi|GCB-MT|11th Nov 2022|peter omondi|maurice|Teressa|||||||
202613|GCB-MT|1st jan 2026|Joan wambui|none|hannah njeri|6431600||tracy njeri 3954756|Israel Githuku 4681696|||
292962|GCB-MT|1st September 2026|Stephen Mwose|Antony|Magdaline|4916541|37679067|Brielle Mbithe|-|||
280265|GCB-MT|1st July 2026|Caroline Maina|Maina|Jane|8812236||||||
202610|GCB-MT|15th November 2025|Mercy Wambui Njer|none|none|21785795 Grace Lucy||shalomlynnnjeri  2739159||||
292964|GCB-MT|1st june 2026|Mary Mbinya|Musyoka|Ruth|9224221|34123070|0212336591 Jayden||||
280315|GCB-MT|1st Aug 2026|Dorcas Mukenyi|Mwanzia|Joyce||22228902|Geoffrey||||
202926|GCB-MT|1st Jan ,2026|Stephen Mwalimu|Mwalimu|Damaris|21 459928|N/A|||||
202604|GCB-MT|14th September 2020|Dennis Mbindyo Mwamuli|Alfred Mwamuli|Catherine Monica|||||||
280321 Geoffery Matata Mbeva|GCB-MT|19th August 2026|Geoffrey Matata Mbeva||Rosina Beth Mbeva 73696420||32512477 Faith Mwende|Nathan Musyoki Matata 0262718439|Ethan Mbeva Matata 0262718432|Carlos Mwendwa Matata 0265294261||
202611|GCB-MT|1st Dec 2025|Robert Muthui Matheka|Julius Matheka|Jedidah Matheka|||||||
280547|GCB-MT|10th Nov 2026|Elphas Okocha Ondu|Steven Ondu|Milkah Ondu|||||||
202601|GCB-MT|11th Nov 2011|Evelyne Mpinda Kinyua|||Sophia Mbiriga 8351177||Rordrique Kimathi - 481336|Imani Raylen - 5167251|||
280322|GCB-MT|15th Aug 2026|Nelson karani||Martha adisa-20035038||N/A|Teddy khainza|N/A|N/A||
202615|GCB-MT|4th April 2019|Emiliana mwanaidi||Diana mwandisha, 8464065||marvin cassiano 22582763|Gybies 0572301813|Asaph 5170301|||
202628|HQ|2015|JANEDRIX AKINYI SADAKA|N/A|JOYCE SAKAKA||N/A|JAMES SADAKSA|JOYBLESSING|||
CELESTINE ATIENO SADAKA|HQ|2015|CELESTINE ATIENO SADAKA|N/A|JOYCE SAKAKA||N/A|LINCOL|IAN|ANDREY||
280314|HQ|AUGUST 1ST 2026|LAZARUS OKECHI|NICODEMUS OGOTI|MARY AJIAMBO||PURITY KABATI|AZARIA  AJIAMBO||||
PATRIC TITO|HQ|2020|PATRIC TITO|TITO NZONGA|FELISTERS TITO||FRIDAH KARIMI|TIFFANY TITO|BARAKA TITO|||
292930|HQ|AUGUST 1ST 2026|EDDY  NYANGORI|JOHN  NYANGORI|HELLENE ACHIENG||N/A|||||
280472|Pwani Oil Products|1ST SEP 2026|Samuel Kikweo Nthenya|Kikweo|Nthenya|N/A|42804535|5986912||||
202619|GCB-TDs|1ST SEP 2024|DENIS MUCHANGI WANJA|N/A|N/A|3657222|33845884||||||
202617|GCB-TDs|1ST NOV 2023|CELESTINE ACHIENG|N/A|N/A|21686696|37131073|3402966|3550299||
202622|GCB-TDs|24TH NOV 2025|ALEX MUKUNZA ODERA|1789894|3962126|N/A|34025189|392203835|1442216536|1442613443||
202623|GCB-TDs|20TH JULY 2024|ESTHER AWUOR AGUTU|7948959|11295135|N/A||501915259||||
202964|GCB-TDs|1ST FEB 2026|PERIS WAITHERA GIKURU|9912441||||161304366|161502936|||
202620|GCB-TDs|17TH MAR 2025|SHARROW IMAMI|4224728|25048563||||||
280319|GCB-TDs|10TH OCT 2026|VIVIAN ATIENO OWUONDA|10024935|20483394||||||
202942|GCB-TDs|2026 JAN|PAUL KHAEMBA WAFULA|1103349|4732318|1103349|||||
280313|GCB-TDs|3RD AUG 2026|STEPHANIE WANJIRU|9280225|12712053|N/A||0371905680||||
202618|GCB-TDs|1ST JULY 2023|JOACHIM BACHWA BACHWA|13606151|23557862||||||
202621|GCB-TDs|5TH MARCH 2025|ANNFRIDAH MAKENA|N/A|13402020|N/A|||||||
280346|GCB-TDs|8TH SEPT 2026|OBATIAH WEKESA MAKHANU|12848951|32350703|N/A|502370256||||||
280423|GCB-TDs|8TH SEPT 2026|Richard Okach Osero|12848951|32350703|N/A|502370256||||||
292958|GCB-TDs|8TH March 2026|Francis Gacheru|12848951|32350703|N/A|502370256||||||
202973|TF-MT|Jan-26|Anastacia Mwende Mutua|12584896|12571589|33067411|N/A|5772864||||
202857|TF-MT|2025|Brenda joy nyongesa|6565657|N/A|N/A|N/A|N/A||||
Bryton Otieno okoth|TF-MT|Nov-26|Bryton Otieno okoth|N/A|22959540|N/A|N/A|N/A||||
292954|TF-MT|Feb-26|Christine Wangu namange|33918462|2059381|N/A|N/A|31848814|1832003833|32224611||
202879|TF-MT|2024|Daniel musyoka|N/A|N/A|N/A|37486040|1308478||||
202899|TF-MT|2023|Daniel Mwangi maina|10787780|10058327|N/A|36946194|2643331|4350577|||
202851|TF-MT|2024|Douglas lidoli lidundu|N/A|1142024|N/A|35819089|N/A||||
202898|TF-MT|2022|Elizabeth Kaluki mbithe|N/A|30992865|N/A|N/A|N/A||||
202838|TF-MT|2023|Elizabeth matinde|N/A|30491044|30005457|N/A|5052470||||
202856|TF-MT|2025|Elizabeth Silvia Botuba|10430483|20545758|N/A|N/A|N/A||||
202927|TF-MT|Jan-26|Esther syokau mosyoki|N/A|12721635|29855331|N/A|N/A||||
202847|TF-MT|2025|Esther Wanjiku|N/A|N/A|N/A|26007857|7871720||||
202853|TF-MT|2025|Eugene Ochieng|5985386|14443973|N/A|42103832|N/A||||
202886|TF-MT|2023|Faith Atieno|16066182|N/A|N/A|N/A|N/A||||
202850|TF-MT|2025|Getrude kisala|5126406|5625403|33633256|26924253|791109279|264794549||
202855|TF-MT|2025|Jackline Njeri chomba|N/A|N/A|N/A|N/A|N/A||||
292982|TF-MT|Feb-26|Janevick moraa|N/A|2058869|2058869|N/A|N/A||||
202860|TF-MT|2025|Mark Alema Mbeche|5339293|13408682|N/A|32173580|264970115||||
Mary Wangari|TF-MT|2024|Mary Wangari|N/A|23395553|N/A|3612145|5953389|5953388|2583144||
202881|TF-MT|2024|Melvin Mumo|N/A|10288319|N/A|39465308|N/A||||
202868|TF-MT|2025|Milka Waweru Nyambura|8483259|30808943|N/A|N/A|362101165||||
202843|TF-MT|2023|Mourin wangui karomo|10502813|10453948|N/A|33400723|26479||||
202865|TF-MT|2025|Nyongesa rendson wekesa|N/A|8038054|N/A|N/A|N/A||||
202842|TF-MT|2025|Peninah awuor olang'o|N/A|13298945|N/A|28715422|264168855|264809974||
202854|TF-MT|2025|Peter omoro|N/A|11131310|N/A|37130958|2302502581||||
202872|TF-MT|2024|Philip Etale|N/A|14446251|N/A|N/A|N/A||||
292952|TF-MT|Feb-26|Protus Ojuma|13170537|23307688|42717879|N/A|N/A||||
Purity Opiyo Anyango|TF-MT|Nov-26|Purity Opiyo Anyango|N/A|8213405|N/A|N/A|685497||||
202844|TF-MT|2025|purity Wambui|12475261|12472997|N/A|N/A|N/A||||
202880|TF-MT|2024|Scholastica kilonzi|1008033|2983637|N/A|N/A|282157||||
202833|TF-MT|2025|Stephen Wesonga Ouma||8615924|||832827|3817366||
Telvin gachanja|TF-MT|Jun-26|Telvin gachanja|N/A|14417026|N/A|33355682|264284946|2839387||
202864|TF-MT|2025|Vincent Otieno Okello|2739631|21348018|N/A|37048476|N/A||||
202870|TF-MT|2025|Vonter Moses Amuto|N/A|21320319|N/A|41465467|N/A||||
202846|TF-MT|2025|Willis Ogumbo othiambo|8671565|11562991|N/A|N/A|N/A||||
202876|TF-MT|2024|Jane wanjiru|359820|4828287|N/A|33036142|1458214|2942546||
202861|TF-MT|Mar-26|Ann Njoroge||||||||||
202963|TF-MT|Oct-26|Fridah Gastaiti||||||||||
Beryl Jeptoo|TF-MT|Jul-26|Beryl Jeptoo|2253273|N/A|N/A|35017099|N/A|N/A||
202871|TF-MT|2024|Loureen Anyango Agutu|N/A|6763274|24720221|27503464|512400592|782234653||
202891|TF-MT|2023|Maryanne Wanjiru Kariuki|7131147|21258218|N/A|22490702|A0701169|A4404579||
Mercy Chepkemoi|TF-MT|2025|Mercy Chepkemoi|7651555|8548725|NA|23779678|121224700|122119234||
202885|TF-MT|2020|Mourine Akoth|10822795|28243742|NA|33548098|4496868||||
280222|TF-MT|Apr-26|Shania Joy|N/A|N/A|13383612|N/A|N/A|N/A||
202874|TF-MT|2025|Valary Chepkoech Bii|1366326|7960048|N/A|N/A|||||
Vallary Akinyi|TF-MT|Jul-26|Vallary Akinyi|NA|20065485|NA|33716569|5059601||||
202878|TF-MT|2024|Brendah Achieng Gumba|N/A|10533906|N/A|N/A|391729842|392200448||
280003|TF-MT|Jun-26|Brian Kang'ethe|N/A|24705142|N/A|N/A|N/A||||
202877|TF-MT|2025|Catherine Awino Agutu||N/A|27422318|4207822|9349719||
202893|TF-MT|2023|Damaris Wekesa|N/A|829543|N/A|29621541||1311904839|1311323602||
Dorine Anyango Odongo|TF-MT|Nov-26|Dorine Anyango Odongo|7328824|6666068|N/A|N/A|2052600642||||
202845|TF-MT|2025|Ebby Kageha lomosi|3243910|6525191|N/A|N/A|67646|1055943||
202867|TF-MT|2025|Eunice Wambui|22158745|25712558|N/A|N/A|1442211376||||
202895|TF-MT|2014|Jane Wairimu|N/A|5981674|NA|NA|39323500|271722809||
280220|TF-MT|Mar-26|Joseph Mumanyi|7936972|10003795|NL|41229249|1849133||||
280507|TF-MT|Nov-26|Manase Karanja Thuo|11154721|21620654|N/A|N/A|N/A|N/A||
70221|TF-MT|2023|Pamela Awuor Nyadodo|N/A|9554703|N/A|22793574|391122658|390515422||
Bartholomew Wekesa musundi|TF-MT|Nov-26|Bartholomew Wekesa musundi|9721630|13561414|N/A|N/A|172117769||||
Rachael Gathoni wangigi|TF-MT|Oct-26|Rachael Gathoni wangigi|8846144|N/A|N/A|N/A|851318363|851610578||
292979|TF-MT|Jul-26|Risper Moraa Momanyi|8730577|N/A|N/A|N/A|246730359||||
292959|TF-MT|Jul-26|Samuel onyango|N/A|13129230|N/A|860805859|N/A|N/A||
202890|TF-MT|2023|John Mwangi||||||||||
280270|TF-MT|Jul-26|Whitney Arot Aturae|N/A|21596130|N/A|||||
202873|TF-MT|2023|Brian Ombwori Osese|1618384|7607080|N/A|37219432|902027|5733030||
202835|TF-MT|2024|Diana Nanjala wafula|21253105|23122140|N/A|32457447|||||
202920|TF-MT|2025|Elvis Shikuku|14678081|1181476|N/A|N/A|N/A|N/A||
202882|TF-MT|2023|Irene Ogutu|NA|5772466|N/A|29341825|N/A|4057128|4198133||
202859|TF-MT|Jan-26|Emma Watindi||||||||||
202849|TF-MT|2025|Jacinta Apondi|N/A|22858932|N/A|N/A|N/A|N/A||
202888|TF-MT|2017|Jackline Kavere Ayiga|521394||23987409|5466522|111414657|111136627|112004194||
202884|TF-MT|2024|Mercy Achieng Onyango|NA|NA|21999525|28376863|7206211|7206057||
202889|TF-MT|2021|Naomi Jeruto Tanui|N/A|20153118|N/A|N/A|9596061||||
202638|Kanji|2018|Teresia mueni kiama|N/A||N/A||||||||
17100|Kanji|2018|doric atieno|N/A||N/A||||||||
202637|Kanji|2018|Clarice achieng omayw|N/A||N/A||||||||
202914|TF-WSL|2025|SAID ROSELINE HERI|N/A|1319025|N/A||9765327||||
202906|TF-WSL|2025|JECINTA KARANJA|N/A|8483221|N/A||30461200||||
202905|TF-WSL|2025|MARY ATIENO|N/A|14438209|N/A||001432321||||
202915|TF-WSL|2025|PAULINE MURATHI|N/A|20964177|N/A||||||||
202916|TF-WSL|2025|ANN NJERI KAREIYA|N/A|6106608|N/A||23524787||||
202913|TF-WSL|2025|TABITHA WANJIKU|N/A|8040754|N/A||33095213||||
202917|TF-WSL|2025|PRUDENCE ACHIENG WANYANGU|N/A|22482407|N/A||37155644||||
292943|TF-WSL|2026|LINDA NALIAKA JUMA|N/A|21927102|N/A||||||||
202908|TF-WSL|2025|PASCALINE NJOKI|N/A|23429425|N/A||||||||
202910|TF-WSL|2025|LUCY NYAMBURA|N/A|14495721|N/A||||||||
292977|TF-WSL|2005|DIANA MUSE|N/A|5675695|N/A||||||||
202907|TF-WSL|2026|JANET WAIRIMU|N/A|10767868|N/A||||||||
280293|TF-WSL|2026|CATHERINE MUKAMI|N/A|16005886|N/A||24041649||||
280223|Antonia|June2026|Sherine Atieno Otieno|N/A||||||||
280225|Antonia|June2026|Stepheny Keziah Wambui Mwangi|10452983|10166506||34439485|1463604|2498854|||
292989|TF-LM|01/04/2026|Dennis kithuka mukiti|||||||||
202792|TF-LM|01/06/2024|Sally Kanaiza Barasa|||||||||
202814|TF-LM|01/03/2023|MUENI KISINGU|||||||||
202820|TF-LM|01/04/2024|Leah Wangui Njeri|||||||||
202887|TF-LM|01/03/2022|INNOLYNE AGUTU ANYANGO|||||||||
280488|TF-LM|01/10/2026|COLLINS OMONDI OTIENO|||||||||
292990|TF-LM|13/04/2026|MOSES KIPKEMBOI MELI|||||||||
280540|TF-LM|11/01/2026|LUKA KANJA MUTHUI|||||||||
202830|TF-LM|10/11/2025|JOAN WANJIRA MAINA|||||||||
202826|TF-LM|01/12/2024|GEORGE ODHIAMBO OWUOTH|||||||||
202818|TF-LM|01/04/2023|PURITY WANGENCHI KARIUKI|||||||||
202813|TF-LM|01/01/2016|Susan Wambui Ndung'u|||||||||
202798|TF-LM|01/02/2025|KEFA MURIMI WAMBETI|||||||||
280336|TF-LM|01/09/2026|RACHAL WATA|||||||||
280333|TF-LM|02/09/2026|Trevor Luga|||||||||
202816|TF-LM|01/06/2023|Gladys nyaga|||||||||
202802|TF-LM|11/11/2025|Kipkemboi Kennedy|||||||||
280324|TF-LM|August 12 2026|Kevin Murimi Mugo||||||||||
202828|TF-LM|01/03/2025|Laura Akumu Barasa||||||||||
202810|TF-LM|01/03/2022|Lucy Muhanji||||||||||
280514|TF-LM|01/10/2026|Maria Mwende Mutua||||||||||
202800|TF-LM|sept 1st 2025|Wairimu Loise||||||||||
202806|TF-LM|FEB. 2023|Mercy Mwikali Muthio||||||||||
202812|TF-LM|01/03/2022|Peter Ondieki Onyoni||||||||||
202904|TF-LM|01/04/2026|George Mbithi||||||||||
202811|TF-LM|01/01/2023|Josiah Manua Misiani||||||||||
280335|TF-LM|01.09.2026|Austine Onyango||||||||||
202323|TF-LM|AUG. 2026|Mary Ann Kabura Njoroge||||||||||
202823|TF-LM|01/08/2024|Ruth Amollo Nyagun||||||||||
202996|TF-LM|09.02.2026|CHRIS IBRAHIM||||||||||
202793|TF-LM|01/05/2024|EVANS MWAITA NGOMA||||||||||
202894|TF-LM|01/04/2026|Gladys Wangeci||||||||||
202797|TF-LM|15/7/2025|Teresa Mwihaki Gichuki||||||||||
202795|TF-LM|SEP.2023|INGAVI JULIUS SESEDA||||||||||
202825|TF-LM|01/08/2024|EMMAH ADHIAMBO WASWA||||||||||
280513|TF-LM|01/09/2026|PATRICK WAHOME NDIRANGU||||||||||
280334|TF-LM|01.09.2026|Edna Atieno Misenya||||||||||
280522|TF-LM|Oct 1st 2026|IRENE NTHAMBI PETER||||||||||
280569|TF-LM|Nov, 2026|Salome Kalekye||||||||||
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

with open('tfmt_seed.txt','w') as f:
    f.write("\n".join(out))

print(f"Done - {len(out)} lines ready in tfmt_seed.txt")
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
    def months_active(d):
        return 1

def calc_shares():
    c=get_db()
    try: rows=c.execute("SELECT id,staff_no,full_names,project,email,month_joined,phone FROM users ORDER BY full_names").fetchall()
    except: rows=[]
    finally: c.close()
    out=[]
    for r in rows:
        mo=1;out.append({"id":r["id"],"code":r["staff_no"],"name":r["full_names"],"project":r["project"],"email":r["email"],"phone":r["phone"],"months":mo})
    tm=sum(x["months"] for x in out); tc=DISTRIBUTABLE; rate=DISTRIBUTABLE/tm if tm else 0
    for x in out: x["per_month"]=round(rate,2);x["share"]=round(x["months"]*rate,2)
    diff=round(DISTRIBUTABLE-sum(x["share"] for x in out),2)
    if out and diff: out[0]["share"]=round(out[0]["share"]+diff,2)
    out.sort(key=lambda x:x["share"],reverse=True);return out,tc,tm,rate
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
    err = ""
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        pwd = request.form.get("password", "").strip()
        conn = get_db()
        row = conn.execute("SELECT * FROM users WHERE full_names=? COLLATE NOCASE AND phone=?", (name, pwd)).fetchone()
        conn.close()
        if row:
            u = dict(row)
            session["user_id"] = u["id"]
            session["name"] = u["full_names"]
            return redirect("/member/dashboard?key=" + str(u["api_key"]))
        err = "Full Names and Phone Number do not match"
    return (
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<style>*{box-sizing:border-box}html,body{margin:0;padding:0;height:100%;font-family:sans-serif;background:linear-gradient(160deg,#0F2040,#1E3A8A)}"
        ".wrap{min-height:100dvh;width:100%;display:flex}"
        ".card{background:#fff;width:100%;min-height:100dvh;padding:40px 26px;text-align:center;display:flex;flex-direction:column;justify-content:center}"
        ".fig{width:110px;height:110px;object-fit:contain;margin:0 auto 10px}"
        ".brand{letter-spacing:3px;color:#C9A227;font-weight:800;font-size:12px}"
        "h1{margin:8px 0 6px;font-size:32px}.sub{color:#6B7280;margin:0 0 22px}"
        ".input{width:100%;padding:16px 18px;border:2px solid #111;border-radius:999px;font-size:16px;margin-top:12px}"
        ".btn{width:100%;padding:16px;border:0;border-radius:999px;background:#2563EB;color:#fff;font-size:17px;font-weight:700;margin-top:16px}"
        ".links{margin-top:18px}.links a{color:#2563EB;text-decoration:none;font-weight:600}</style>"
        "<div class='wrap'><div class='card'>"
        "<img class='fig' src='/fig.png'>"
        "<div class='brand'>FIG BRANDS</div><h1>Welfare</h1>"
        "<p class='sub'>Login with your Full Names</p>"
        "<p style='color:red'>" + err + "</p>"
        "<form method='POST'>"
        "<input class='input' name='name' placeholder='Full Names'>"
        "<input class='input' type='password' name='password' placeholder='Password = Phone Number'>"
        "<button class='btn'>Confirm & Login</button></form>"
        "<div class='links'><a href='/register'>No account? Register</a></div>"
        "</div></div>"
    )
def login():
    err = ""
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        pwd = request.form.get("password", "").strip()
        con = db()
        row = con.execute(
            "SELECT * FROM members WHERE name=? AND phone=?",
            (name, pwd),
        ).fetchone()
        con.close()
        if row:
            session["staff_number"] = row["staff_number"]
            session["user_id"] = row["id"]
            session["name"] = row["name"]
            return redirect("/community")
        err = "Name and Phone Number do not match"
    return (
        "<style>body{background:linear-gradient(160deg,#0F2040,#1E3A8A);margin:0;font-family:sans-serif}"
        ".wrap{min-height:100vh;display:flex;align-items:center;justify-content:center;padding:20px}"
        ".card{background:#fff;width:100%;max-width:380px;border-radius:24px;padding:32px 26px;text-align:center;box-shadow:0 20px 50px rgba(0,0,0,.35)}"
        ".logo{width:64px;height:64px;background:#C9A227;border-radius:50%;margin:0 auto 12px;display:flex;align-items:center;justify-content:center;font-size:30px}"
        ".brand{letter-spacing:3px;color:#C9A227;font-weight:800;font-size:12px}"
        "h1{margin:8px 0 6px;font-size:28px}"
        ".sub{color:#6B7280;margin:0 0 22px}"
        ".input{width:100%;padding:15px 18px;border:2px solid #111;border-radius:999px;font-size:16px;box-sizing:border-box;margin-top:12px}"
        ".btn{width:100%;padding:15px;border:0;border-radius:999px;background:#2563EB;color:#fff;font-size:17px;font-weight:700;margin-top:16px}"
        ".links{margin-top:18px;font-size:14px}"
        ".links a{color:#2563EB;text-decoration:none;font-weight:600}</style>"
        "<div class='wrap'><div class='card'>"
        "<div class='logo'>💎</div>"
        "<div class='brand'>FIG BRANDS</div>"
        "<h1>Welfare</h1>"
        "<p class='sub'>Login with your Full Names</p>"
        "<p style='color:red'>" + err + "</p>"
        "<form method='POST'>"
        "<input class='input' name='name' placeholder='Full Names'>"
        "<input class='input' type='password' name='password' placeholder='Password = Phone Number'>"
        "<button class='btn'>Confirm & Login</button>"
        "</form>"
        "<div class='links'><a href='/register'>No account? Register</a></div>"
        "</div></div>"
    )
                )
@app.route("/community")
                u = None
        if u:
            session["staff_no"] = staff
            return redirect("/members")
        msg = "<p style='color:red;text-align:center'>Staff Number not found. Please register first.</p>"
    body = (
        "<style>"
        "body{background:linear-gradient(160deg,#0F2040,#1E3A8A);margin:0;font-family:sans-serif}"
        ".wrap{min-height:100vh;display:flex;align-items:center;justify-content:center;padding:20px}"
        ".card{background:#fff;width:100%;max-width:380px;border-radius:24px;padding:32px 26px;text-align:center;box-shadow:0 20px 50px rgba(0,0,0,.35)}"
        ".logo{width:64px;height:64px;background:#C9A227;border-radius:50%;margin:0 auto 12px;display:flex;align-items:center;justify-content:center;font-size:30px}"
        ".brand{letter-spacing:3px;color:#C9A227;font-weight:800;font-size:12px}"
        "h1{margin:8px 0 6px;font-size:32px;letter-spacing:2px}"
        ".sub{color:#6B7280;margin:0 0 22px}"
        ".input{width:100%;padding:15px 18px;border:2px solid #111;border-radius:999px;font-size:16px;box-sizing:border-box;outline:none}"
        ".btn{width:100%;padding:15px;border:0;border-radius:999px;background:#2563EB;color:#fff;font-size:17px;font-weight:700;margin-top:14px}"
        ".links{margin-top:18px;font-size:14px}"
        ".links a{color:#2563EB;text-decoration:none;font-weight:600}"
        "</style>"
        "<div class='wrap'><div class='card'>"
        "<div class='logo'>💎</div>"
        "<div class='brand'>FIG BRANDS</div>"
        "<h1>Welfare</h1>"
        "<p class='sub'>Enter your Staff Number to continue</p>"
        + msg +
        "<form method='POST'>"
        "<input class='input' name='staff_no' placeholder='Staff Number'>"
        "<button class='btn'>Confirm & Login</button>"
        "</form>"
        "<div class='links'><a href='/register'>No Staff Number? Register</a><br><br><a href='/create-member'>Create Member</a></div>"
        "</div></div>"
    )
    return body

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
def profile2(staff_no):
    c = get_db()
    u = c.execute("SELECT * FROM users WHERE staff_no=?", (staff_no,)).fetchone()
    if not u:
        try:
            u = c.execute("SELECT * FROM members WHERE staff_no=? OR full_names=?", (staff_no, staff_no)).fetchone()
        except Exception:
            u = None
    if not u:
        return "Member not found <a href='/members'>Back</a>"
    return shell("Profile", "<div class='card'><h1>" + str(u.get("full_names") or u.get("name") or staff_no) + "</h1><p>" + str(u.get("email") or "") + "</p><p>" + str(u.get("phone") or "") + "</p></div>")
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
@app.route("/fig.png")
def serve_fig():
    return send_file("fig.png", mimetype="image/png") if os.path.exists("fig.png") else ("", 404)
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
       data = [d for d in data if ql in (d.get("full_names") or "").lower() or ql in (d.get("staff_no") or "").lower() or ql in (d.get("project") or "").lower()]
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
        pr = d["project"]
        nm = d.get("full_names") or d.get("name") or ""
        initial = (nm.strip()[0].upper() if nm.strip() else "M")
        jm = int(str(d.get("month_joined") or d.get("joined") or d.get("join_date") or d.get("date_joined") or d.get("date") or d.get("created") or d.get("created_at") or "").split("-")[1]) if "-" in str(d.get("month_joined") or d.get("joined") or d.get("join_date") or d.get("date_joined") or d.get("date") or d.get("created") or d.get("created_at") or "") else 1
        months_active = 1
        cards += "<div style='background:#fff;border:1px solid #E5E7EB;border-radius:20px;padding:16px;margin-bottom:16px'>"
        cards += "<div style='display:flex;gap:14px;align-items:center'><div style='width:56px;height:56px;border-radius:50%;background:#0f2a44;color:#fff;display:flex;align-items:center;justify-content:center;font-size:24px;font-weight:700;flex-shrink:0'>" + initial + "</div>"
        cards += "<div>" + str(d.get("staff_no") or d.get("code") or "") + " - " + pr + "</div>"
        cards += "<div style='margin-top:8px'><span style='background:#e6f5ee;color:#1a7a5a;padding:5px 12px;border-radius:20px;font-size:13px'>Active Member</span> <span style='background:#eef0ff;color:#4a4a9a;padding:5px 12px;border-radius:20px;font-size:13px'>" + pr + "</span></div></div></div>"
        cards += "<div style='display:grid;grid-template-columns:1fr 1fr;border-top:1px solid #eee;margin-top:14px'>"
        cards += "<div style='padding:12px 0'><div style='color:#888;font-size:12px'>STAFF NO</div><b>" + str(d.get("staff_no") or d.get("code") or "") + "</b></div>"
        cards += "<div style='padding:12px 0'><div style='color:#888;font-size:12px'>PROJECT</div><b>" + pr + "</b></div>"
        cards += "<div style='padding:12px 0;border-top:1px solid #eee'><div style='color:#888;font-size:12px'>FULL NAMES</div><b>" + nm + "</b></div>"
        cards += "<div style='padding:12px 0;border-top:1px solid #eee'><div style='color:#888;font-size:12px'>SHAREOUT</div><b>KES " + format(d["share"], ",.2f") + "</b></div>"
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
@app.route("/register", methods=["GET", "POST"])
def register_page():
    if request.method == "POST":
        name = request.form.get("name") or ""
        email = request.form.get("email") or ""
        phone = request.form.get("phone") or ""
        project = request.form.get("project") or "FIG"
        if not name or not email:
            body = "<div class='card'><p>Please fill Name and Email</p><a class='btn2' href='/register'>Back</a></div>"
            return shell("Register", body)
        try:
            c = get_db()
            c.execute(
                "INSERT INTO members (full_names, email, phone, project) VALUES (?,?,?,?)",
                (name, email, phone, project),
            )
            c.commit()
            c.close()
        except Exception as e:
            body = "<div class='card'><p>Register failed: " + str(e) + "</p><a class='btn2' href='/register'>Back</a></div>"
            return shell("Register", body)
        body = "<div class='card'><h2>Welcome, " + name + "</h2><p>You are registered!</p><a class='btn2' href='/login'>Go to Login</a></div>"
        return shell("Register", body)
    body = (
        "<div class='card'>"
        "<h1>Join F.I.G BRANDS</h1>"
        "<p style='color:#6B7280'>Welfare System - KES 300 Monthly</p>"
        "<form method='POST'>"
        "<label>Full Names</label><input class='input' name='name' placeholder='e.g. Jane Wanjiru'>"
        "<div style='margin-top:12px'><label>Email</label><input class='input' name='email' placeholder='you@email.com'></div>"
        "<div style='margin-top:12px'><label>Phone</label><input class='input' name='phone' placeholder='+254...'></div>"
        "<div style='margin-top:12px'><label>Project</label><input class='input' name='project' value='FIG'></div>"
        "<div style='margin-top:16px'><button class='btn'>Register</button></div>"
        "</form>"
        "<p style='margin-top:14px'><a href='/login'>Already registered? Login</a></p>"
        "</div>"
    )
    return shell("Register", body)
@app.route("/create-member", methods=["GET", "POST"])
def create_member():
    if request.method == "POST":
        name = request.form.get("name") or ""
        email = request.form.get("email") or ""
        phone = request.form.get("phone") or ""
        project = request.form.get("project") or "FIG"
        staff = request.form.get("staff_no") or ""
        if not name:
            body = "<div class='card'><p>Please enter Full Names</p><a class='btn2' href='/create-member'>Back</a></div>"
            return shell("Create Member", body)
        try:
            c = get_db()
            c.execute(
                "INSERT INTO members (full_names, email, phone, project, staff_no) VALUES (?,?,?,?,?)",
                (name, email, phone, project, staff),
            )
            c.commit()
            c.close()
        except Exception as e:
            body = "<div class='card'><p>Failed: " + str(e) + "</p><a class='btn2' href='/create-member'>Back</a></div>"
            return shell("Create Member", body)
        body = "<div class='card'><h2>Created!</h2><p>" + name + " added to " + project + "</p><a class='btn2' href='/members'>View Members</a> <a class='btn2' href='/create-member'>Create Another</a></div>"
        return shell("Create Member", body)
    body = (
        "<div class='card'>"
        "<h1>+ Create Member</h1>"
        "<p style='color:#6B7280'>Add a new member to F.I.G BRANDS</p>"
        "<form method='POST'>"
        "<label>Full Names *</label><input class='input' name='name' placeholder='e.g. Mary Wanjiku'>"
        "<div style='margin-top:12px'><label>Staff No / Code</label><input class='input' name='staff_no' placeholder='e.g. FIG001'></div>"
        "<div style='margin-top:12px'><label>Email</label><input class='input' name='email' placeholder='you@email.com'></div>"
        "<div style='margin-top:12px'><label>Phone</label><input class='input' name='phone' placeholder='+254...'></div>"
        "<div style='margin-top:12px'><label>Project</label><input class='input' name='project' value='FIG'></div>"
        "<div style='margin-top:16px'><button class='btn'>Create Member</button></div>"
        "</form>"
        "<p style='margin-top:14px'><a href='/members'>Back to Members</a></p>"
        "</div>"
    )
    return shell("Create Member", body)
