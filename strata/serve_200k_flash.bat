@echo off
REM ============================================================
REM Strata serve launcher for Qwen3.8-Flash-Next (qwen4exp, IQ2_XS)
REM ctx 200000 + resource limits (mirror of serve_200k.bat):
REM   VRAM  <= 95%  (--vram-margin 1000 MB)
REM   CPU   <= 85%  (--threads 20 of 24 logical cores)
REM   RAM   headroom (--ram-margin 4096 MB)
REM   KV    q8 (like Ollama OLLAMA_KV_CACHE_TYPE=q8_0)
REM   idle  unload after 1h
REM Usage: serve_200k_flash.bat [model-blob-path]
REM ============================================================
setlocal
set "STRATA_NVRTC=D:\AI\ollama\program\lib\ollama\cuda_v13\nvrtc64_130_0.dll"
set "PATH=D:\AI\ollama\program\lib\ollama\cuda_v13;%PATH%"
set "MODEL=%~1"
if "%MODEL%"=="" set "MODEL=D:\AI\Strata\Models\IQ2_XS\Qwen3.8-Flash-Next-GSQ-RCO-IQ2_XS-00001-of-00002.gguf"
echo [strata] serve model=%MODEL%
echo [strata] limits: ctx=200000 kv=q8 vram-margin=1000 threads=20 ram-margin=4096 auto-unload=3600
"D:\AI\tools\strata\rustingstrata.exe" serve --gpu --model "%MODEL%" --alias qwen3.8-flash-next --addr 127.0.0.1:8080 --ctx 200000 --kv q8 --vram-margin 1000 --threads 20 --ram-margin 4096 --auto-unload 3600
endlocal
