@echo off
REM ============================================================
REM Strata calibrate launcher for Qwen3.8-Flash-Next (qwen4exp, IQ2_XS)
REM ctx 200000 + resource limits (same as serve_200k.bat):
REM   VRAM margin 1000 MB, KV q8, CUDA via Ollama NVRTC
REM Writes the per-model calibration file later `serve` runs read.
REM Usage: calibrate_200k.bat [model-path] [minutes]
REM ============================================================
setlocal
set "STRATA_NVRTC=D:\AI\ollama\program\lib\ollama\cuda_v13\nvrtc64_130_0.dll"
set "PATH=D:\AI\ollama\program\lib\ollama\cuda_v13;%PATH%"
set "MODEL=%~1"
if "%MODEL%"=="" set "MODEL=D:\AI\Strata\Models\IQ2_XS\Qwen3.8-Flash-Next-GSQ-RCO-IQ2_XS-00001-of-00002.gguf"
set "MINUTES=%~2"
if "%MINUTES%"=="" set "MINUTES=30"
echo [strata] calibrate model=%MODEL%
echo [strata] ctx=200000 kv=q8 vram-margin=1000 minutes=%MINUTES%
"D:\AI\tools\strata\rustingstrata.exe" calibrate --model "%MODEL%" --gpu --ctx 200000 --kv q8 --vram-margin 1000 --minutes %MINUTES% --out "D:\AI\Strata\calibrate\flash"
endlocal
