from pathlib import Path
import xml.etree.ElementTree as E
import hashlib
ns='http://wixtoolset.org/schemas/v4/wxs'; E.register_namespace('',ns)
def el(parent,tag,**kw): return E.SubElement(parent,'{%s}%s'%(ns,tag),kw)
def ident(prefix,path): return prefix+hashlib.sha256(str(path).encode()).hexdigest()[:20]
root=E.Element('{%s}Wix'%ns)
p=el(root,'Package',Name='Campus Map Anchors',Manufacturer='Campus Map Anchors',Version='1.0.0',UpgradeCode='C7872C7E-0A61-46C2-8E05-32E2AA7E5901',Scope='perUser')
el(p,'MajorUpgrade',DowngradeErrorMessage='A newer version is already installed.')
el(p,'MediaTemplate',EmbedCab='yes')
el(p,'Icon',Id='AppIcon',SourceFile='app.ico')
el(p,'Property',Id='ARPPRODUCTICON',Value='AppIcon')
standard=el(p,'StandardDirectory',Id='LocalAppDataFolder'); target=el(standard,'Directory',Id='INSTALLFOLDER',Name='CampusMapAnchors')
files=Path('dist/CampusMapAnchors'); ids=[]
def walk(folder,node):
 for entry in sorted(folder.iterdir()):
  if entry.is_dir(): walk(entry,el(node,'Directory',Id=ident('d',entry.relative_to(files)),Name=entry.name))
  else:
   cid=ident('c',entry.relative_to(files)); ids.append(cid); comp=el(node,'Component',Id=cid,Guid='*')
   attrs={'Id':'AppExe' if entry.name=='CampusMapAnchors.exe' and entry.parent==files else ident('f',entry.relative_to(files)),'Source':str(entry.resolve()),'KeyPath':'yes'}
   el(comp,'File',**attrs)
walk(files,target)
for directory,name in [('DesktopFolder','桌面'),('ProgramMenuFolder','開始選單')]:
 standard=el(p,'StandardDirectory',Id=directory); cid='Shortcut'+directory; ids.append(cid)
 comp=el(standard,'Component',Id=cid,Guid='*')
 el(comp,'Shortcut',Id='Link'+directory,Name='校園地圖錨點',Target='[INSTALLFOLDER]CampusMapAnchors.exe',WorkingDirectory='INSTALLFOLDER',Icon='AppIcon')
 el(comp,'RegistryValue',Root='HKCU',Key='Software\\CampusMapAnchors',Name=directory,Type='integer',Value='1',KeyPath='yes')
feature=el(p,'Feature',Id='Main',Title='Campus Map Anchors')
for cid in ids: el(feature,'ComponentRef',Id=cid)
E.ElementTree(root).write('installer.wxs',encoding='utf-8',xml_declaration=True)
