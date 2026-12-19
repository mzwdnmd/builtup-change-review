"""Assemble a stand-alone Colab notebook from versioned source and examples."""

import base64
import hashlib
import io
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
cells = []


def cell(src, md=False, hide=False):
    x = dict(
        cell_type="markdown" if md else "code",
        id=f"bcr-{len(cells):02}",
        metadata={"cellView": "form", "jupyter": {"source_hidden": True}} if hide else {},
        source=src.strip().splitlines(keepends=True),
    )
    if not md:
        x.update(outputs=[], execution_count=None)
    cells.append(x)


cell(
    """
# Built-up Change Review · 1.0
### 从候选变化到可复核的英文交付件

**首次使用**　选择 CPU，保留默认设置，点击「全部运行」。笔记本包含两个真实样区的数据、CNN 权重和可查看的代码。默认案例无需 Google Drive、GEE 项目或 GPU。仅缺少 Python 依赖时联网安装。最后一步下载 ZIP，解压并打开 **index.html** 和 **report.html**。

**Run all on CPU** for the Austin case. Select Aurora for a spatial transfer case. The CNN ranks evidence. Labels and areas always come from the categorical maps. Results include GeoJSON, CSV, aligned GeoTIFFs, metadata and an English brief.

| Source | Valid year settings | Region |
|---|---|---|
| austin | 2022–24 or 2021–23 | Full, sample, bbox or uploaded GeoJSON |
| aurora | 2022–24 | Full, bbox or uploaded GeoJSON |
| earth | Three complete calendar years from 2016 | Small bbox, drawing or uploaded GeoJSON plus an EE-enabled project |
| local | Three ordered years | Three aligned classified GeoTIFFs, one file per prompt |

**自定义范围**　两个案例可从交互页框选并下载 AOI.geojson，选择 upload 后传入。其他地点选择 earth，填入自己的 Google Cloud 项目 ID，选择 bbox、upload 或 draw。draw 会加载在线底图，请先导出绘制的多边形，再上传 GeoJSON。使用 10 米网格，外接矩形最多 100 万像元。只有 earth 分支需要 Earth Engine 授权。不要在笔记本内填写令牌或密钥。
""",
    True,
)
cell("""
#@title 1 · Configure the job / 设置任务
SOURCE = "austin" #@param ["austin", "aurora", "earth", "local"]
AREA = "full" #@param ["full", "sample", "bbox", "upload", "draw"]
YEARS = "2022,2023,2024" #@param {type:"string"}
INCLUDE_OPEN_SPACE = False #@param {type:"boolean"}
BBOX = "-97.58,30.19,-97.52,30.25" #@param {type:"string"}
PROJECT = "" #@param {type:"string"}
NAME = "Study area" #@param {type:"string"}
LOCAL_CLASSES = "0,1" #@param {type:"string"}
LOCAL_TARGETS = "1" #@param {type:"string"}
RETRAIN = False #@param {type:"boolean"}
AUTO_DOWNLOAD = True #@param {type:"boolean"}
# Use the last two switches to retrain the CNN or control Colab downloads.
""")
cell("""
#@title 2 · Runtime / 环境
import sys, tempfile, importlib, importlib.metadata as im, subprocess, json
from pathlib import Path
from IPython.display import display, HTML
from packaging.requirements import Requirement
specs = ['numpy>=1.26,<3','Pillow>=10,<14','rasterio>=1.4,<2','shapely>=2,<3']
if SOURCE=='earth': specs.append('earthengine-api>=1.5,<2')
if AREA=='draw': specs.append('folium>=0.16')
if RETRAIN: specs+=['torch>=2.3,<3','scikit-learn>=1.4,<2']
missing=[]
for spec in specs:
    pkg=Requirement(spec)
    try:
        if im.version(pkg.name) not in pkg.specifier: missing.append(spec)
    except im.PackageNotFoundError:
        missing.append(spec)
if missing:
    subprocess.check_call([sys.executable,'-m','pip','install','--quiet',*missing])
workspace=Path(tempfile.mkdtemp(prefix='bcr-'))
print('Working directory',workspace)
years=tuple(int(a) for a in YEARS.split(','))
try:
    from google.colab import files as colab_files
except ImportError:
    colab_files=None
""")
cell(
    """
## Frozen inputs / 数据与代码

The next blocks hold checksummed small-area rasters, imagery, model weights and the viewer template. Python sources follow in inspectable module cells. All files are written into a fresh temporary directory. Keep a downloaded copy of your outputs.

**案例来源**　[USGS Annual NLCD](https://doi.org/10.5066/P94UXNTS). Contains modified Copernicus Sentinel data (2021–2024). The optional [Dynamic World](https://developers.google.com/earth-engine/datasets/catalog/GOOGLE_DYNAMICWORLD_V1) workflow uses class 6 votes with at least three observations and a 60% cutoff. It has a different definition from NLCD.
""",
    True,
)
buf = io.BytesIO()
files = sorted(
    list((ROOT / "data").rglob("*"))
    + list((ROOT / "models").glob("*"))
    + [ROOT / "examples/austin-subset.geojson", ROOT / "bcr/viewer.html"]
)
files = [p for p in files if p.is_file()]
with zipfile.ZipFile(buf, "w") as z:
    for f in files:
        z.writestr(
            zipfile.ZipInfo(f.relative_to(ROOT).as_posix(), (2026, 12, 18, 0, 0, 0)),
            f.read_bytes(),
            compress_type=zipfile.ZIP_DEFLATED,
            compresslevel=9,
        )
payload = base64.b64encode(buf.getvalue()).decode()
parts = [payload[k : k + 450000] for k in range(0, len(payload), 450000)]
for i, a in enumerate(parts):
    txt = "\n".join(a[j : j + 400] for j in range(0, len(a), 400))
    cell(
        f'#@title Embedded data / 内置数据 {i + 1} of {len(parts)}\nblock{i} = """\n{txt}\n"""',
        hide=True,
    )
cell(
    """
#@title 3 · Verify the embedded snapshot / 校验数据包
import io, zipfile, base64, hashlib
data=base64.b64decode(''.join([PARTS]))
if hashlib.sha256(data).hexdigest()!='CHECK':raise ValueError('Corrupt embedded archive')
with zipfile.ZipFile(io.BytesIO(data)) as z:
    for key in z.namelist():
        dest=(workspace/key).resolve()
        if not dest.is_relative_to(workspace.resolve()):raise ValueError('Unsafe archive path')
        dest.parent.mkdir(exist_ok=True,parents=True)
        dest.write_bytes(z.read(key))
print('SHA-256 verified')
""".replace("PARTS", ",".join(f"block{k}" for k in range(len(parts)))).replace(
        "CHECK", hashlib.sha256(buf.getvalue()).hexdigest()
    )
)
for f in sorted((ROOT / "bcr").glob("*.py")):
    if f.name == "__main__.py":
        continue
    source = f.read_text(encoding="utf-8")
    assert "'''" not in source
    cell(
        f"#@title Package module · {f.name}\nsource=r'''"
        + source
        + f"'''\n_ = (workspace/'bcr'/'{f.name}').write_text(source,encoding='utf-8')\n",
        hide=True,
    )
cell("""
#@title 4 · Activate the local package / 激活本地模块
import sys
for module in list(sys.modules):
    if module=='bcr' or module.startswith('bcr.'):del sys.modules[module]
sys.path.insert(0,str(workspace))
importlib.invalidate_caches()
from bcr.sources import bundled,local,dates
from bcr.earth import earth,make_grid
from bcr.pipeline import run
from bcr.model import DEFAULT
dates(years)
if AREA=='sample' and SOURCE!='austin':raise ValueError('The sample polygon belongs to Austin.')
if SOURCE=='earth' and (AREA=='full' or not PROJECT.strip()):raise ValueError('Select bbox, upload or draw, then enter your Earth Engine project ID.')
if INCLUDE_OPEN_SPACE and SOURCE not in ('austin','aurora'):raise ValueError('Open space is an NLCD option.')
if AREA=='draw':
    import folium
    from folium.plugins import Draw
    west,south,east,north=map(float,BBOX.split(','))
    preview=folium.Map(location=[(south+north)/2,(west+east)/2],zoom_start=13)
    Draw(export=True,filename='AOI.geojson',draw_options=dict(polyline=False,circle=False,marker=False,circlemarker=False)).add_to(preview)
    print("Draw and export one polygon. Upload it at the prompt below. 绘制多边形后点击 Export，然后在下方上传。")
    display(preview)
""")
cell("""
#@title 5 · Select the AOI / 读取研究区
def upload_one(name):
    if colab_files is None:
        return Path(input('Local path for '+name+' ').strip())
    print('Choose exactly one file for',name)
    result=colab_files.upload()
    if len(result)!=1:raise ValueError('One file required')
    dest=workspace/name
    dest.write_bytes(next(iter(result.values())))
    return dest
aoi=None
if AREA=='sample':aoi=workspace/'examples/austin-subset.geojson'
if AREA=='bbox':aoi=list(map(float,BBOX.split(',')))
if AREA in ('draw','upload'):aoi=upload_one('area.geojson')
if SOURCE=='earth':
    polygon,tx,w,h=make_grid(aoi)
    print('Earth Engine 10 m grid',w,h)
if SOURCE=='local':
    local_files=[upload_one(f'map-{y}.tif') for y in years]
""")
cell("""
#@title 6 · Optional CNN training / 可选训练，默认直接使用内置权重
weights=DEFAULT
if RETRAIN:
    from bcr.train import fit
    trained=Path(tempfile.mkdtemp(dir=workspace))/'weights'
    metrics=fit(trained,device='auto')
    weights=trained/'rgb-change-v1.npz'
else:
    metrics=json.loads((workspace/'models/metrics.json').read_text())
print('Training set · Austin 2021 → 2022')
print('Temporal test · Austin shares 2022 with training. Spatial transfer · Aurora')
for city,values in metrics['evaluation'].items():
    print(city, 'matched NLCD entry pixels in top 1%', values['cnn']['entry_cells_in_top_1pct'],
          'vs',values['rgb_difference']['entry_cells_in_top_1pct'],'by RGB difference')
print('Proxy labels only. CNN scores apply to the two 2022–2024 NLCD main examples.')
""")
cell("""
#@title 7 · Compute and verify / 运行分析
if SOURCE in ('austin','aurora'):
    scene=bundled(SOURCE,years,INCLUDE_OPEN_SPACE,model=weights).clip(aoi)
elif SOURCE=='earth':
    scene=earth(aoi,years,PROJECT,NAME,login=True)
elif SOURCE=='local':
    scene=local(local_files,years,tuple(map(int,LOCAL_TARGETS.split(','))),tuple(map(int,LOCAL_CLASSES.split(','))),NAME).clip(aoi)
else:
    raise ValueError('Unknown source')
session=Path(tempfile.mkdtemp(prefix='job-',dir=workspace))
out=session/'results'
result=run(scene,out)
s=result['m']['summary']
print('Patches',s['patches'],'· Gross candidate area',s['area_ha'],'ha · Net class change',s['net_ha'],'ha')
print('Follow-up flags',s['flags'])
print('Valid pair',s['valid_pair'],'· Excluded',s['excluded_pair'])
if SOURCE in ('austin','aurora') and years==(2022,2023,2024) and AREA=='full' and not INCLUDE_OPEN_SPACE:
    assert (s['patches'],s['candidate_px'])=={'austin':(98,143),'aurora':(192,864)}[SOURCE]
if AREA=='sample' and years==(2022,2023,2024) and not INCLUDE_OPEN_SPACE:
    assert s['candidate_px']==27
# Display the report body in the notebook. The full HTML is included in the ZIP.
from IPython.display import Image as Preview
import re
for im in re.findall(r'data:image/jpeg;base64,([A-Za-z0-9+/=]+)',result['report'])[:1]:
    display(Preview(data=base64.b64decode(im),width=360))
print(scene.meta['credit'])
""")
cell(
    """
## Handoff / 交付

Open **index.html** locally. Choose a next action for each patch. Save progress as JSON before closing the tab. The English brief includes your notes if you download it from the viewer. GeoJSON and CSV share the run and patch IDs. Each exported class raster has three ordered bands.

**下载后再关闭运行时**。如自动下载被浏览器拦截，请从左侧文件面板按下方路径下载 ZIP。账户授权、真实项目访问和数据使用权限由你控制。模型只作辅助排序，复核前请确认时间、地类和影像质量。
""",
    True,
)
cell("""
#@title 8 · Download the results / 下载结果
import shutil
if RETRAIN:shutil.copytree(trained,out/'retrained')
archive=shutil.make_archive(str(session/'Builtup_Review_Results'),'zip',root_dir=out)
print(archive)
if AUTO_DOWNLOAD and colab_files is not None:colab_files.download(archive)
""")
nb = dict(
    nbformat=4,
    nbformat_minor=5,
    cells=cells,
    metadata={
        "kernelspec": {
            "name": "python3",
            "language": "python",
            "display_name": "Python 3",
        },
        "language_info": {"name": "python"},
        "colab": {"name": "Builtup_Review_1.0.ipynb", "provenance": []},
    },
)
dest = ROOT / "notebooks/Builtup_Review_1.0.ipynb"
dest.write_text(json.dumps(nb, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(dest.name, len(cells), dest.stat().st_size)
