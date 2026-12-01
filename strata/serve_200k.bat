@echo off
REM ============================================================
REM Strata serve launcher (daily runtime)
REM ctx 200000 + resource limits:
REM   VRAM  <= 95%  (--vram-margin 1000 MB left free of 16311)
REM   CPU   <= 85%  (--threads 20 of 24 logical cores)
REM   RAM   headroom (--ram-margin 4096 MB)
REM   KV    q8 (like Ollama OLLAMA_KV_CACHE_TYPE=q8_0)
REM   idle  unload after 1h (like Ollama keep_alive 1h)
REM Usage: serve_200k.bat [model-blob-path]
REM   default model = qwen3.6-35b-a3b (fastest, 180 t/s @ 200k)
REM ============================================================
setlocal
set "STRATA_NVRTC=D:\AI\ollama\program\lib\ollama\cuda_v13\nvrtc64_130_0.dll"
set "PATH=D:\AI\ollama\program\lib\ollama\cuda_v13;%PATH%"
set "MODEL=%~1"
if "%MODEL%"=="" set "MODEL=D:\AI\ollama\models\blobs\sha256-df27a780435b7b45c2597536112ea3cb091f8544c3d0c3318d9f4258b31f7adf"
echo [strata] serve model=%MODEL%
echo [strata] limits: vram-margin=1000 threads=20 ram-margin=4096 kv=q8 auto-unload=3600
"D:\AI\tools\strata\rustingstrata.exe" serve --gpu --model "%MODEL%" --alias qwen3.6-35b-a3b --addr 127.0.0.1:8080 --ctx 200000 --kv q8 --vram-margin 1000 --threads 20 --ram-margin 4096 --auto-unload 3600
endlocal
