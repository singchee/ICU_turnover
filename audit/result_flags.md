# Results with patterns worth checking

Wide comma rows, SLK-581-like tokens, full timestamps. Each needs a look: column-name lists and code can match too.

## Call 55 | Bash | DIRECT READ OF DATA (check)

```
cd "/c/Users/singc/OneDrive - nh.org.au/Research/ANZICS Data" && head -c 3000 2416_APD.csv | head -n 4 | cut -c1-1500; echo; echo ---; head -c 4 2416_APD.csv | od -c | head -2; cat "/c/PyProjects/ICU_turnover/EDA.ipynb"
```

- line 1: 159 comma fields (wide row?)
- line 2: 185 comma fields (wide row?)
- line 2: full timestamp
- line 3: full timestamp

## Call 58 | Bash | other

```
S="C:/Users/singc/AppData/Local/Temp/claude/s/138819998729/scratchpad"
cat > "$S/make_fake.py" <<'EOF'
import random, sys
out = sys.argv[1]
random.seed(1)
rows = ["ID,AdmitDTM,FinYr,AGE,SEX,CODE,Lactate,lactate,Notes"]
for i in range(30000):
    age = random.choice(["45", "67.5", "", "NULL", " 70"])
    code = random.choice(["012", "120", "A1"])
    note = random.choice(["", "ok", '"multi\r\nline"', '"a, b"'])
    rows.append(f"{i},2012-04-{random.randint(1,28):02d} 20:47:00.000,2011-12,{age},{random.choice('MF')},{code},{random.random()*10:.6f},,{note}")
rows.insert(500, "1,2,3")  # malformed row
with open(out, "wb") as f:
    f.write(b"\xef\xbb\xbf" + "\r\n".join(rows).encode() + b"\r\n")
EOF
cd "$S" && /c/PyProjects/ICU_turnover/.venv/Scripts/python.exe -I make_fake.py fake.csv && /c/Py
```

- line 17: full timestamp

## Call 59 | Bash | other

```
S="C:/Users/singc/AppData/Local/Temp/claude/s/138819998729/scratchpad"; cd "$S" && PYTHONIOENCODING=utf-8 /c/PyProjects/ICU_turnover/.venv/Scripts/python.exe /c/PyProjects/ICU_turnover/explore_apd.py fake.csv --out "$S/reports" --max-rows 5000 --skip-raw-scan 2>/dev/null | sed -n '/Column profile/,/Inferred/p'
```

- line 4: full timestamp

## Call 116 | Bash | other

```
cd "/c/PyProjects/ICU_turnover/Output/Executive_Summary" && grep -v "^IcuAdmitYYYY\|^ICUAdmitFinYr" code_frequencies.csv | column -s, -t; echo; grep "^ICUAdmitFinYr" code_frequencies.csv | tr '\n' ' '; echo; grep "alive_discharge_hour\|alive_discharge_weekday" discharge_timing.csv | tr '\n' ' '
```

- line 117: 52 comma fields (wide row?)
- line 118: 94 comma fields (wide row?)

## Call 139 | Bash | other

```
cd "C:/Users/singc/AppData/Local/Temp/claude/s/529868472629/scratchpad/apd" && mkdir -p x && cd x && unzip -o -q ../subfmt.xlsx && grep -o '<t[^>]*>[^<]*</t>' xl/sharedStrings.xml | sed 's/<[^>]*>//g' | tr '\n' ' ' | head -c 3000
```

- line 1: SLK-581-like token

