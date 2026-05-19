from fastapi import HTTPException,status
from sqlalchemy.ext.asyncio import AsyncSession
import subprocess,psutil,gc,ctypes

from app.utils.job_tracker import AsyncJobTracker

def get_ram_usage():
    vm = psutil.virtual_memory()
    return {
        'used_gb': round(vm.used/(1024**3),2),
        'total_gb': round(vm.total/(1024**3),2),
        'percent': vm.percent
    }

async def flush_ram(db: AsyncSession):
    async with AsyncJobTracker('system_flush_ram',session=db):
        pre_stats = get_ram_usage()
        
        gc.collect()
        try:
            libc = ctypes.CDLL('libc.so.6')
            libc.malloc_trim(0)
        except Exception as e:
            pass
        
        cmd = 'sync && echo 3 > /proc/sys/vm/drop_caches'

        try:
            result = subprocess.run(
                cmd,shell=True,check=True,capture_output=True,text=True
            )

            post_stats = get_ram_usage()

            return {
                'success': True,
                'message': 'Server memory flushed successfully',
                'detail': result.stdout.strip(),
                'data': {
                    'before': pre_stats,
                    'after': post_stats,
                    'diff': {
                        'released_gb': round(max(0,pre_stats['used_gb']-post_stats['used_gb']),2),
                        'percent_reduction': round(max(0,pre_stats['percent']-post_stats['percent']),2)
                    }
                }
            }
        except subprocess.CalledProcessError as e:
            error_msg = e.stderr if e.stderr else str(e)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f'Server execution failed. Permission denied or command error: {error_msg.strip()}'
            )
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f'Unexpected server error: {str(e)}'
            )
