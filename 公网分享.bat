@echo off
title 学生成绩分析系统 - 公网隧道
echo ============================================
echo   正在启动公网访问...
echo   请稍等，获取公网地址中...
echo ============================================
echo.

REM 方式1: 用 Node.js localtunnel（无需注册）
cd /d "%~dp0"
npx --yes localtunnel --port 8000

pause
