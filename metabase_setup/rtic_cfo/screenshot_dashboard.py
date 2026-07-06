#!/usr/bin/env python3
"""
screenshot_dashboard.py
========================
Inicia sesión en Metabase local, navega al dashboard 79 y toma una captura de pantalla
para verificar la estética y el correcto renderizado de las 6 visualizaciones.
"""

import asyncio
import os
import sys
from playwright.async_api import async_playwright

MB_URL = "http://localhost:3001"
MB_USER = "david@datalive.com"
MB_PASS = "DatalivePassword2026!"
DASHBOARD_URL = f"{MB_URL}/dashboard/79"

# Ruta para guardar la captura en el directorio de artefactos
ARTIFACT_DIR = "/Users/david.jok/.gemini/antigravity/brain/817179c8-cea6-47bf-ad8b-9c85f39fb904"
SCREENSHOT_PATH = os.path.join(ARTIFACT_DIR, "dashboard_screenshot.png")

async def main():
    print("Iniciando Playwright (Chromium headless)...")
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(viewport={"width": 1600, "height": 1200})
        page = await context.new_page()

        print(f"Navegando a la página de login: {MB_URL}/auth/login...")
        await page.goto(f"{MB_URL}/auth/login")
        await page.wait_for_timeout(3000)

        # Rellenar formulario de login
        print("Rellenando credenciales de Metabase...")
        try:
            # Esperar a los inputs estándar de Metabase
            await page.fill("input[name=username]", MB_USER)
            await page.fill("input[name=password]", MB_PASS)
            print("Enviando formulario...")
            await page.click("button[type=submit]")
            await page.wait_for_timeout(5000) # Esperar a iniciar sesión
        except Exception as e:
            print(f"❌ Error al interactuar con el login: {e}")
            # Si falla, intentamos interactuar mediante selectores más generales
            try:
                inputs = await page.query_selector_all("input")
                if len(inputs) >= 2:
                    await inputs[0].fill(MB_USER)
                    await inputs[1].fill(MB_PASS)
                    btn = await page.query_selector("button")
                    if btn:
                        await btn.click()
                        await page.wait_for_timeout(5000)
            except Exception as ex:
                print(f"❌ Error fatal en login fallback: {ex}")
                await browser.close()
                sys.exit(1)

        print(f"Navegando al Dashboard 79: {DASHBOARD_URL}...")
        await page.goto(DASHBOARD_URL)
        
        print("Esperando 12 segundos para que se ejecuten las consultas y rendericen los gráficos...")
        await page.wait_for_timeout(12000)

        # Capturar la pantalla
        print(f"Guardando captura de pantalla en: {SCREENSHOT_PATH}...")
        os.makedirs(ARTIFACT_DIR, exist_ok=True)
        await page.screenshot(path=SCREENSHOT_PATH, full_page=True)
        print("✅ Captura de pantalla completada exitosamente.")

        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())
