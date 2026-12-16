import pandas as pd

# Change this to your file name
df = pd.read_excel("members.xlsx")  # or pd.read_csv("members.csv")

# Clean column names
df.columns = [c.strip().lower() for c in df.columns]
print(df.columns.tolist())  # should show ['member','project','m-pesa','months']

out = []
for _, r in df.iterrows():
    name = str(r['member']).strip()
    project = str(r['project']).strip()
    mpesa = str(r['m-pesa']).strip().replace(".0","")
    months = int(float(r['months'] or 1))
    # code = STAFF NO - use M-PESA last 4 or row number
    code = mpesa[-4:] if len(mpesa) >= 4 else str(len(out)+1)
    out.append(f"{name}|{project}|{mpesa}|{months}|{code}")

with open("tfmt_seed.txt","w") as f:
    f.write("\n".join(out))

print(f"Done - {len(out)} members")
