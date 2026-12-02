Get-Process -Name strata,rustingstrata -ErrorAction SilentlyContinue | ForEach-Object { $_.PriorityClass = 'BelowNormal'; "set: $($_.Id) $($_.ProcessName) BelowNormal" }
