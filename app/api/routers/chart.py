from fastapi import APIRouter,Query
from typing import List,Optional

from app.api.services.chart_service import ChartService 

router = APIRouter()

TITLE = '圖表 Title'
THEME_DESC = """選擇風格。您可以輸入以下支援的主題名稱：
** 最推薦 / 常用風格：**
* `seaborn-v0_8`：預設的風格，現代且柔和。
* `dark_background`：全黑背景，適合做深色模式的儀表板。
* `ggplot`：模仿 R 語言中最經典的 ggplot2 繪圖風格。
* `fivethirtyeight`：模仿國外知名數據新聞網站的風格。
* `bmh`：Bayesian Methods for Hackers 風格，乾淨洗鍊。
* `tableau-colorblind10`：Tableau 軟體的色盲友善配色。

** 其他 Seaborn 系列變體：**
* `seaborn-v0_8-whitegrid`、`seaborn-v0_8-darkgrid`
* `seaborn-v0_8-white`、`seaborn-v0_8-dark`
* `seaborn-v0_8-pastel`、`seaborn-v0_8-muted`、`seaborn-v0_8-bright`

** 傳統/特殊風格：**
* `classic`、`grayscale`、`Solarize_Light2`
"""
CANDLE_THEME_DESC = """K線圖專用風格。您可以輸入以下支援的主題名稱：
* `charles`：(預設) 經典的查爾斯風格。
* `nightclouds`： 強烈推薦，非常好看的深色模式。
* `yahoo`：模仿 Yahoo Finance 的配色風格。
* `binance`：模仿虛擬貨幣交易所 幣安 (Binance) 的風格。
* `blueskies`：淺藍底色風格。
* `mike`：另一種深色系風格。
* `classic`：傳統白底黑框的 K 線。
* 其他內建：`checkers`、`starsandstripes`、`brasil`、`sas`
"""
X_LINE_EXAMPLE = ['01','02','03','04','05','06','07','08','09','10','11','12']
Y_LINE_EXAMPLE = ['71,48,136,115,138,136,144,129,132,162,164,165','74,73,117,91,96,89,90,94,87,94,89,95']

@router.post('/line',summary='生成多線折線圖')
async def get_line_chart(
    title: str = Query(...,example='台泥 - 歷年單月營收',description=TITLE),
    theme: str = Query('seaborn-v0_8-dark',description=THEME_DESC),
    x_line: List[str] = Query(...,example=X_LINE_EXAMPLE),
    line_labels: List[str] = Query(...,example=['2024年單月營收','2023年單月營收'],description='每一條線的名稱 (將顯示於圖例)'),
    y_lines: List[str] = Query(...,example=Y_LINE_EXAMPLE,description='每條線的 Y 軸數值 (請用逗號分隔)'),
    x_label: str = Query(...,example='月份',description='X 軸單位'),
    y_label: str = Query(...,example='營收 (億)',description='Y 軸單位')
):
    return await ChartService.generate_line_chart(title,theme,x_line,line_labels,y_lines,x_label,y_label)

@router.post('/bar',summary='生成柱狀圖')
async def get_bar_chart(
    title: str = Query(...,example='台泥 - 歷年單月營收',description=TITLE),
    theme: str = Query('seaborn-v0_8-dark',description=THEME_DESC),
    x_line: List[str] = Query(...,example=X_LINE_EXAMPLE,description='X 軸時間線'),
    y_line: List[float] = Query(...,example=[10,20,15,19,28,37,64,51,38,29,64,83],description='Y 軸參數'),
    x_label: str = Query(...,example='月份',description='X 軸單位'),
    y_label: str = Query(...,example='營收 (萬)',description='Y 軸單位')
):
    return await ChartService.generate_bar_chart(title,theme,x_line,y_line,x_label,y_label)

@router.post('/pie',summary='生成圓餅圖')
async def get_pie_chart(
    title: str = Query(...,example='Market Share',description=TITLE),
    theme: str = Query('seaborn-v0_8',description=THEME_DESC),
    x: List[str] = Query(...,example=['Apple','Samsung','Google','Others'],description='分類標籤'),
    y: List[float] = Query(...,example=[45,25,10,20],description='數值比例')
):
    return await ChartService.generate_pie_chart(title,theme,x,y)

@router.post('/candle',summary='生成 K 線圖')
async def get_candle_chart(
    title: str = Query(...,example='Stock Price',description=TITLE),
    theme: str = Query('charles',description=CANDLE_THEME_DESC),
    x: List[str] = Query(...,example=['2024-01-01','2024-01-02','2024-01-03'],description='X 軸時間線 (YYYY-MM-DD)'),
    open_price: List[float] = Query(...,alias='open',example=[100,102,101],description='開盤價'),
    high: List[float] = Query(...,example=[105,106,108],description='最高價'),
    low: List[float] = Query(...,example=[98,99,100],description='最低價'),
    close: List[float] = Query(...,example=[102,101,107],description='收盤價'),
    volume: Optional[List[float]] = Query(None,example=[1000,1500,1200],description='交易量 (選填)'),
    y_name: str = Query(...,example='價格 (USD)',description='Y 軸單位')
):
    return await ChartService.generate_candle_chart(title,theme,x,open_price,high,low,close,volume,y_name)

@router.post('/mixed',summary='生成混合圖表 (同圖表疊加折線、柱狀、面積)')
async def get_mixed_chart(
    title: str = Query(...,example='年度營收與達成率分析',description=TITLE),
    theme: str = Query('seaborn-v0_8-dark',description=THEME_DESC),
    x_line: List[str] = Query(...,example=X_LINE_EXAMPLE,description='X 軸時間線'),
    series_labels: List[str] = Query(...,example=['2024年營收(柱狀)','2023年營收(面積)','預估趨勢(折線)'],description='資料列名稱 (將顯示於圖例)'),
    series_types: List[str] = Query(...,example=['bar','area','line'],description="每條資料的圖表類型 (可填入 'line', 'bar', 'area')"),
    y_series: List[str] = Query(...,example=[
        '71,48,136,115,138,136,144,129,132,162,164,165',
        '74,73,117,91,96,89,90,94,87,94,89,95',
        '80,60,120,100,120,110,120,110,110,130,140,150'
    ],description='各資料列的 Y 軸數值 (請用逗號分隔)'),
    x_label: str = Query(...,example='月份',description='X 軸單位'),
    y_label: str = Query(...,example='數值',description='Y 軸單位')
):
    return await ChartService.generate_mixed_chart(
        title,theme,x_line,series_labels,series_types,y_series,x_label,y_label
    )
