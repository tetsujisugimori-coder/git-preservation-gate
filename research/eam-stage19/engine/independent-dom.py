from pathlib import Path
import sys
from playwright.sync_api import sync_playwright
import os
binary=Path(os.environ['CHROMIUM_PATH'])
html=Path(sys.argv[1]).resolve().as_uri()
audit={'normal':'一致','listing':'掲載漏れ','missing':'原物欠損','offline':'保存先オフライン','denied':'取得権限不足','conflict':'競合候補','sameHash':'一致'}
witness={'normal':'隔離候補は再照合に一致','all':'区別できません','ledger':'HOLD','inventory':'HOLD','ticket':'HOLD','offline':'UNKNOWN','denied':'UNKNOWN','sameDomain':'UNKNOWN','compete':'HOLD','change':'HOLD','unissued':'HOLD','late':'HOLD'}
count=0
with sync_playwright() as p:
 b=p.chromium.launch(executable_path=str(binary),args=['--no-sandbox'])
 print('browser',b.version)
 for w in [320,390,1280]:
  page=b.new_page(viewport={'width':w,'height':860})
  errs=[]; remote=[]
  page.on('pageerror', lambda e: errs.append(str(e)))
  page.on('request',lambda r: remote.append(r.url) if not r.url.startswith('file:') else None)
  page.goto(html)
  for name,exp in audit.items():
   page.select_option('#audit-select',name)
   row=page.locator('#audit-result').inner_text()
   assert exp in row,(name,row)
   if name in ['offline','denied','listing']: assert '原物欠損' not in row,(name,row)
   if name == 'listing': assert '隔離候補' in row
   count+=1
  for name,exp in witness.items():
   page.select_option('#witness-select',name)
   page.wait_for_function("s => document.querySelector('#witness-result').innerText.includes(s) && document.querySelector('#witness-result').innerText.includes('実書込み：0')",arg=exp)
   count+=1
  page.select_option('#witness-select','normal')
  page.select_option('#witness-select','late')
  page.wait_for_function("()=>document.querySelector('#witness-result').innerText.includes('遅着')")
  assert not errs and not remote,(errs,remote)
  assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
  print('width',w,'no horizontal overflow, scripts clean, no network')
  count+=4
  page.close()
 b.close()
print(count,'checks')
