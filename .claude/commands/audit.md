Audita el proyecto completo sin modificar nada:
1. Lee config.py y verifica que todas las sucursales tienen endpoints configurados
2. Busca selectores CSS hardcodeados dentro de /agents (deberían estar en config.py)
3. Verifica que cada agente tiene try/except en sus métodos principales
4. Revisa consolidador.py: identifica casos donde datos malformados podrían pasar sin error
5. Comprueba que requirements.txt incluye todas las imports reales del código
6. Identifica archivos en /scratch que podrían ser código muerto
Escribe el resultado en scratch/audit_report.md con prioridad Alta / Media / Baja. No implementes nada.
