import json, os, datetime, webbrowser
from system_info import ps, run

LINKS = {"NVIDIA": "https://www.nvidia.com/Download/index.aspx", "AMD": "https://www.amd.com/en/support", "Intel": "https://www.intel.com/content/www/us/en/support/detect.html"}
QUERY = """$d=@(Get-CimInstance Win32_PnPSignedDriver | Where-Object DeviceName | ForEach-Object {@{id=$_.DeviceID;name=$_.DeviceName;maker=$_.Manufacturer;provider=$_.DriverProviderName;cls=$_.DeviceClass;ver=$_.DriverVersion;date=$(if($_.DriverDate){$_.DriverDate.ToString('yyyy-MM-dd')}else{''})}});
$b=@(Get-CimInstance Win32_PnPEntity | Where-Object {$_.ConfigManagerErrorCode -ne 0} | ForEach-Object {@{id=$_.DeviceID;name=$_.Name;code=$_.ConfigManagerErrorCode}});
ConvertTo-Json -Compress -Depth 3 @{drivers=$d;bad=$b}"""

def scan():
    data = json.loads(ps(QUERY))
    bad = {b["id"]: b for b in data["bad"]}
    limit = (datetime.date.today() - datetime.timedelta(days=3 * 365)).isoformat()
    rows = []
    for d in data["drivers"]:
        if d["id"] in bad: status = "bad"
        elif not d["date"] or not d["ver"] or (d["date"] < limit and "microsoft" not in (d["provider"] or "").lower()): status = "old"
        else: status = "ok"
        rows.append({**d, "status": status})
    known = {d["id"] for d in data["drivers"]}
    rows += [{"id": i, "name": b["name"] or i, "maker": f"code {b['code']}", "cls": "", "ver": "", "date": "", "status": "bad"} for i, b in bad.items() if i not in known]
    return sorted(rows, key=lambda r: (["bad", "old", "ok"].index(r["status"]), (r["name"] or "").lower()))

def rescan(): return run(["pnputil", "/scan-devices"])
def device_manager(): os.startfile("devmgmt.msc")
def open_vendor(name): webbrowser.open(LINKS[name])
