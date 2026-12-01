from pathlib import Path
import re
p=Path(__file__).resolve().parent
for file in ['tv-ngas.html','tradingview3845.html','publisher3845.html']:
 s=(p/file).read_text(encoding='utf-8')
 print(file)
 for pattern in [r'FXCM:NGAS',r'(?:full_name|pro_name).{0,3}(?:\\+)?":(?:\\+)?"FXCM',r'America/New_York',r'(?:"|\\")session(?:"|\\"):',r'(?:"|\\")timezone(?:"|\\"):',r'initial_capital=100000']:
  print(pattern,[s[m.start()-15:m.start()+125] for m in list(re.finditer(pattern,s))[:3]])
