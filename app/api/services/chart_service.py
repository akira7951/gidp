from fastapi import HTTPException,status
from fastapi.responses import StreamingResponse
from typing import List,Optional
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
import mplfinance as mpf
import pandas as pd
import numpy as np
import io,os

# load global font information handle chinese character display issues
current_dir = os.path.dirname(os.path.abspath(__file__))
font_path = os.path.abspath(os.path.join(current_dir,'../../static/fonts/NotoSansTC-Regular.ttf'))

FONT_NAME = None

try:
    font_manager.fontManager.addfont(font_path)
    prop = font_manager.FontProperties(fname=font_path)
    FONT_NAME = prop.get_name()
except Exception as e:
    print(f'Failed to load custom font. Falling back to system default Chinese fonts. Error: {e}')
    
class ChartService:
    @staticmethod
    def _apply_theme_and_font(theme: str):
        """Dynamically apply theme and force the reloading of the font"""
        try:
            plt.style.use(theme)
        except Exception:
            plt.style.use('default')
        
        if FONT_NAME:
            plt.rcParams['font.family'] = FONT_NAME
        else:
            # fallback if the custom font file is not found, use common system chinese fonts
            plt.rcParams['font.sans-serif'] = ['Microsoft JhengHei','PingFang TC','SimHei','Arial Unicode MS','sans-serif']
        
        plt.rcParams['axes.unicode_minus'] = False
    
    @staticmethod
    def _validate_xy(x: list,y: list):
        """Validate if the lengths of X and Y match for single line/bar/pie charts"""
        if len(x) != len(y):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail='The lengths of X and Y data do not match')
    
    @staticmethod
    def _save_and_stream(fig,dpi: int=100):
        """Shared logic for exporting images"""
        buf = io.BytesIO()
        plt.tight_layout()
        fig.savefig(buf,format='jpg',dpi=dpi)
        plt.close(fig)
        buf.seek(0)
        return StreamingResponse(buf,media_type='image/jpeg')
    
    @staticmethod
    async def generate_line_chart(title: str,theme: str,x: List[str],line_labels: List[str],y_lines: List[str],x_name: str,y_name: str):
        if len(line_labels) != len(y_lines):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail='The number of labels (line_labels) does not match the number of data lines (y_lines)')
        
        ChartService._apply_theme_and_font(theme)
        fig,ax = plt.subplots(figsize=(12,6))
        
        for idx,y_str in enumerate(y_lines):
            try:
                y_data = [float(val.strip()) for val in y_str.split(',')]
            except ValueError:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail=f'Line {idx+1} ({line_labels[idx]}) contains non-numeric formats. Please ensure numbers are separated by commas')
            
            if len(x) != len(y_data):
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail=f'The number of data points ({len(y_data)}) in Line {idx+1} ({line_labels[idx]}) does not match the length of the X-axis ({len(x)})')
            
            ax.plot(x,y_data,marker='o',linewidth=2,label=line_labels[idx])
        
        ax.set_title(title)
        ax.set_xlabel(x_name)
        ax.set_ylabel(y_name)
        ax.legend(loc='best')
        
        return ChartService._save_and_stream(fig)
    
    @staticmethod
    async def generate_bar_chart(title: str,theme: str,x: List[str],y: List[float],x_name: str,y_name: str):
        ChartService._validate_xy(x,y)
        ChartService._apply_theme_and_font(theme)
        
        fig,ax = plt.subplots(figsize=(12,6))
        ax.bar(x,y)
        ax.set_title(title)
        ax.set_xlabel(x_name)
        ax.set_ylabel(y_name)
        
        return ChartService._save_and_stream(fig)
    
    @staticmethod
    async def generate_pie_chart(title: str,theme: str,x: List[str],y: List[float]):
        ChartService._validate_xy(x,y)
        ChartService._apply_theme_and_font(theme)
        
        fig,ax = plt.subplots(figsize=(10,8))
        ax.pie(y,labels=x,autopct='%1.1f%%',startangle=140)
        ax.set_title(title)
        
        return ChartService._save_and_stream(fig)
    
    @staticmethod
    async def generate_candle_chart(
        title: str,
        theme: str,
        x: List[str],
        open_price: List[float],
        high: List[float],
        low: List[float],
        close: List[float],
        volume: Optional[List[float]],
        y_name: str
    ):
        length = len(x)
        if not all(len(lst) == length for lst in [open_price,high,low,close]):
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,detail='The lengths of all data lists in the candlestick chart must match the length of the time array (x)')
        
        if volume and len(volume) != length:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail='The length of the volume data does not match the other data arrays')
        
        # set global font specifically for candlestick charts (independent of _apply_theme_and_font, as styles are controlled by mpf)
        if FONT_NAME:
            plt.rcParams['font.family'] = FONT_NAME
        else:
            plt.rcParams['font.sans-serif'] = ['Microsoft JhengHei','PingFang TC','SimHei','Arial Unicode MS','sans-serif']
        plt.rcParams['axes.unicode_minus'] = False
        
        buf = io.BytesIO()
        data = {'Open': open_price,'High': high,'Low': low,'Close': close}
        if volume:
            data['Volume'] = volume
        
        df = pd.DataFrame(data,index=pd.to_datetime(x))
        
        try:
            mpf.plot(
                df,type='candle',style=theme,
                title=title,
                ylabel=y_name,
                volume=bool(volume),
                figsize=(12,6),
                savefig=dict(fname=buf,format='jpg',dpi=100)
            )
        except Exception as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail=f'Error plotting candlestick chart, possibly due to an invalid style: {str(e)}')
        
        buf.seek(0)
        return StreamingResponse(buf,media_type='image/jpeg')

    @staticmethod
    async def generate_mixed_chart(
        title: str,theme: str,x: List[str], 
        series_labels: List[str],series_types: List[str],y_series: List[str], 
        x_name: str,y_name: str
    ):
        # validate if the lengths match
        if not (len(series_labels) == len(series_types) == len(y_series)):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, 
                detail="The number of labels (series_labels), types (series_types), and data lines (y_series) must match"
            )

        # convert comma-separated strings to lists of floats
        parsed_y_data = []
        for idx,y_str in enumerate(y_series):
            try:
                y_data = [float(val.strip()) for val in y_str.split(',')]
                parsed_y_data.append(y_data)
            except ValueError:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail=f'Series {idx+1} contains non-numeric formats')
            
            if len(x) != len(y_data):
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail=f'The number of data points in series {idx+1} does not match the length of the X-axis')

        # apply theme and initialize chart
        ChartService._apply_theme_and_font(theme)
        fig, ax = plt.subplots(figsize=(12,6))
        
        theme_colors = plt.rcParams['axes.prop_cycle'].by_key()['color']
        
        bar_count = sum(1 for t in series_types if t.strip().lower() == 'bar')
        current_bar_index = 0
        x_indexes = np.arange(len(x))
        bar_width = 0.8/max(1,bar_count)

        ax.set_xlim(-0.5,len(x)-0.5)

        # loop to draw each data layer
        for idx, y_data in enumerate(parsed_y_data):
            c_type = series_types[idx].strip().lower()
            label = series_labels[idx]
            
            series_color = theme_colors[idx % len(theme_colors)]

            if c_type == 'bar':
                offset = (current_bar_index-bar_count/2+0.5)*bar_width
                ax.bar(x_indexes+offset,y_data,width=bar_width,color=series_color,label=label,alpha=0.9)
                current_bar_index+=1
            elif c_type == 'area':
                x_area = np.concatenate([[-0.5],x_indexes,[len(x)-0.5]])
                y_area = np.concatenate([[y_data[0]],y_data,[y_data[-1]]])
                ax.fill_between(x_area,y_area,color=series_color,alpha=0.3,label=label)
                ax.plot(x_area,y_area,color=series_color,linewidth=2,alpha=0.9)
            elif c_type == 'line':
                ax.plot(x_indexes,y_data,color=series_color,marker='o',linewidth=2,label=label,zorder=4)
            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, 
                    detail=f"Unsupported chart type: '{c_type}'. Only 'line', 'bar', and 'area' are supported"
                )

        # replace numeric X-axis coordinates with actual text labels
        ax.set_xticks(x_indexes)
        ax.set_xticklabels(x)

        ax.set_title(title)
        ax.set_xlabel(x_name)
        ax.set_ylabel(y_name)
        ax.legend(loc='best')
        
        return ChartService._save_and_stream(fig)
