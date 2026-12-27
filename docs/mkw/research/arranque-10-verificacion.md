# Mario Kart World 1.8.0 en Switch V1

> [!NOTE]
> **Registro histórico — proyecto discontinuado (2026-12-27).** Este documento conserva la evidencia y las limitaciones de su momento; las tareas pendientes no son planes activos. Véase el [estado final del proyecto](../final-status.md).

## ¿Está garantizado el décimo arranque?

**No.** Las pruebas comprueban rutas concretas de inicialización y sincronización. Ninguna ejecuta el juego completo sobre Horizon y la GPU de una Switch V1.

La última evidencia física sigue siendo el noveno arranque. El candidato actual corrige una pérdida de tareas que reproduje en los tres grupos con el paquete `427067f`. El perfil conserva la topología lógica y dimensiona las colas según la capacidad del lote. La ejecución de las instrucciones originales en el host permite comprobar este mecanismo por separado.

El [análisis del original 0.1.5](upstream-015.md) documenta la actualización gráfica posterior, el lector de shaders y la protección del registro durante el arranque. Se conserva el perfil de trabajadores.

## Cómo identificar el candidato actual

| Dato | Valor |
| --- | --- |
| Versión | 1.8.0, actualización 917504 |
| Perfil de arranque | 19 parches, 11 de ellos para trabajadores, y 195 instrucciones añadidas |
| Huella SHA-256 de `game.ini` | `0149bae8254144cbad5db2dab4a016d7fc5d5eef496d4e62b7fc9ac61363a527` |
| Último cambio de la lógica de arranque | [`873f83e`](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/873f83ed2dce78a96d8a0f4a4e960c04a08f10e1) |
| Identificador de la compilación ARM64 local limpia | `a5a03d2ffa5a881b` |
| SHA-256 local de `o2n-game.nso` | `aa0644faf9f66de8afb3c1c9a20fba6fb3337b52321ef0bf650cc7151b41db11` |
| Artefactos posteriores | [MKW first boot runtime en main](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/workflows/mkw-first-boot.yml?query=branch%3Amain) |

Usar juntos el runtime y el perfil del ZIP generado para la misma revisión. Cada paquete incluye `COMMIT`, `TOOLCHAIN`, `UAM_ID` y `SHA256SUMS`. El verificador compara el commit completo y las huellas antes de probar las instrucciones. El ZIP experimental carece del juego, las claves y el instalador NSP.

Los paquetes `3b7a503` y `427067f` incluían el mismo runtime `4736814ea159c0e7` y el perfil de 169 instrucciones. Quedan como referencia histórica. La [verificación anterior](https://github.com/kbdfh98uv/Ounce2NX-MKW/blob/427067f/docs/mkw/research/arranque-10-verificacion.md) conserva las huellas y los resultados de esa versión.

## Qué cambió y cómo se comprobó

### Puntero nulo del noveno arranque

En el ejecutable original, la tabla de inicialización necesita una fila por cada bit de la máscara `0x3e`. Son cinco. Con el antiguo cambio global de seis a tres, la construcción recorría únicamente los núcleos 0, 1 y 2. Inicializaba dos filas. El recorrido posterior intentaba notificar la tercera con un puntero nulo. La reproducción dio el mismo fallo en `MAIN+0x5d01c4`, con `x0 = 0` y retorno en `MAIN+0x5d01d0`. El perfil actual conservó los seis núcleos lógicos y notificó las cinco filas en la prueba.

La comparación de los arranques octavo y noveno usa una revisión inferida para el octavo. Los binarios de Actions comparados coincidían. En el perfil variaban el cambio global y la ventana compartida de GPU de 256 KiB. Los cuatro pools observados antes del aborto superaban el límite individual de 64 KiB para compartir. El registro y la reproducción respaldan la explicación de la tabla nula. El comportamiento posterior de la memoria compartida sigue abierto.

### Identidad del hilo que distribuye el trabajo

Si el hilo no tiene una identidad lógica fija en su almacenamiento local, el motor puede leer números de núcleo distintos al publicar el participante, excluir a su sustituto y detener al trabajador correspondiente. Un cambio entre esas lecturas podía duplicar un participante o detener a uno que aún tenía tareas. La versión anterior falló en 43 de 60 cambios forzados de núcleo. Las 24 pruebas de control con identidad estable pasaron. Es un riesgo reproducido en simulación. El registro físico carece de evidencia de esa migración concreta.

Los tres repartidores y las dos rutas de espera ahora conservan la identidad publicada para ese lote reducido. Se ejecutan las consultas originales. Las esperas de finalización siguen requiriendo señales reales del código del motor.

### Pérdida de trabajo por acumulación de tareas

La cola original tiene ocho posiciones detrás de un buzón. Al fusionar destinos, el motor podía dar por entregada una tarea sin espacio para guardarla. El primer candidato `51f9a8c` queda descartado. La siguiente comparación usa tareas sintéticas, con el código de reparto y de ejecución de MAIN 1.8.0.

| Tareas solicitadas | Distribución original | Candidato descartado | 3b7a503 |
| ---: | ---: | ---: | ---: |
| 12 | 12 | 9 | 12 |
| 15 | 15 | 9 | 15 |
| 16 | 16 | 9 | 16 |
| 27 | 27 | 9 | 27 |

La revisión `427067f` reservaba 64 posiciones por participante, además de su buzón. Volví a probar el ZIP de Actions con el constructor de lotes del juego y demoré al consumidor hasta que el hilo que distribuye terminó de colocar las tareas. Los tres constructores reprodujeron el mismo límite. En el caso de 66 tareas faltó una ejecución y la espera de finalización no pudo concluir.

### Colas según la capacidad declarada por el motor

| Tareas listas para un solo destino | Ejecutadas con `427067f` | Ejecutadas con el perfil actual |
| ---: | ---: | ---: |
| 65 | 65 | 65 |
| 66 | 65 | 66 |
| 127 | 65 | 127 |
| 1.536 | Sin medición | 1.536 |
| 4.800 | Sin medición | 4.800 |

El perfil lee la capacidad del lote asociado una sola vez en la creación. Cada participante recibe una cola de esa capacidad, con un mínimo de 64 entradas. En la mayor prueba, una tarea ocupó el buzón y 4.799 quedaron en cola. La comprobación exige orden de entrega, número exacto de ejecuciones, respeto de las dependencias, señales reales del trabajador y liberación de la tabla. Hice que el índice empezara cerca del final de la cola para comprobar también la vuelta al principio.

Las [tres configuraciones estudiadas](native-core-budget.md#queue-capacity-from-the-owners-batch) requieren 150, 48 y 36 KiB para las colas, respectivamente. Con una de cada tipo serían 234 KiB en total, 228,5 KiB más que antes del cambio, sin contar el redondeo del asignador. La configuración y la simultaneidad reales pueden variar. Un lote ajeno de mayor tamaño o más entregas simultáneas que las previstas siguen fuera de la cobertura.

También se redujo el trabajo de asignar los destinos de cada tarea. Para una mezcla fija de 512 tareas, el emulador contó 4.689 instrucciones ARM64 desde el salto al adaptador hasta el retorno. El perfil anterior ejecutaba 5.200. La prueba mide instrucciones. La duración real, los accesos a memoria y los FPS en la Switch V1 quedan por medir.

## Resultados automatizados

| Prueba | Resultado |
| --- | --- |
| ExeFS privado de la actualización 917504 | Cinco módulos, 15 segmentos y 19 instrucciones originales coincidentes |
| Reescritura para Cortex-A57 | 14.412.728 instrucciones analizadas entre los cinco módulos |
| Perfil público | 127 pruebas aprobadas, incluida la de vaciado concurrente del registro |
| Pruebas específicas de MKW en la revisión anterior | 115 aprobadas con un compilador de host que activa ASan y UBSan en las pruebas C que lo usan. Se solapan con el conjunto anterior |
| Matriz de activación | 1.536 casos de máscaras, 288 del hilo que reparte y seis pruebas de vuelta de las colas |
| Shaders de MAIN | 40 módulos y 45 combinaciones de entrada verificadas en el host |
| Contribución del menú para 1.0.0 | Ninguna de las 11 instrucciones originales coincidió en la misma dirección de 1.8.0 |
| Video | Dos fotogramas VP9 sintéticos, conversión a RGBA/BGRA, errores de creación y eventos de sincronización |

| Matriz de estrés | Escenarios | Ejecuciones de tareas | Finalizaciones de trabajadores |
| --- | ---: | ---: | ---: |
| Grafos de dependencias y orden de ejecución | 360 | 2.520 | 720 |
| Identidad lógica y tres consultas por reparto | 888 | 6.216 | 1.850 |
| Reutilización del mismo grupo | 216 | 1.512 | 450 |
| Presión comparada con la distribución original | 24 | 420 | 84 |
| Tamaño variable y participantes demorados | 216 | 2.880 | 450 |
| Ráfagas de 54 o 64 tareas en un único destino | 36 | 2.124 | 72 |
| Lotes completos de 65 a 4.800 tareas, vuelta de cola y liberación | 21 | 9.420 | 42 |
| Lotes de 66 tareas sin destino fijo y con dependencias, con dos, tres u ocho ejecuciones por tarea | 18 | 5.148 | 63 |
| **Total** | **1.779** | **30.240** | **3.731** |

Los 39 escenarios nuevos ejecutan el constructor de lotes de MAIN. La prueba de repeticiones compara el grupo original con el reducido. En ambas rutas deben ejecutarse todas las llamadas de un padre antes de que empiece su dependiente. Las pruebas usan programación cooperativa y cuerpos de tarea sintéticos. Algunas combinaciones de núcleos son deliberadamente más amplias que las permitidas por una sola máscara de afinidad.

La primera versión del ensayo de grafos grandes reservaba pocas entradas para las dependencias terminales. Se corrigió la reserva y se repitió la matriz antes de atribuir las pérdidas a las colas. La comparación de cuatro cargas con el constructor original permitió aislar el fallo.

## Verificación de la compilación 56ecbe4 y la tarjeta simulada

Pasaron los controles de [identidad](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/49709085375) y [compilación ARM64](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/49709085218). Los commits posteriores pueden cambiar el ZIP y el campo `COMMIT` aunque contengan el mismo runtime. Las huellas de la tabla inicial corresponden al perfil actual y a la compilación local que se indica allí.

Comparé el NSO de Actions descomprimido con una compilación local limpia. El código ejecutable y los datos modificables coincidieron. En los datos de solo lectura difieren la nota de compilación y un byte en `selftest_fsh.dksh` a la altura de `0x12dba5`. Este shader pertenece al diagnóstico de rendimiento, que estaba desactivado en el registro del noveno arranque. El [análisis anterior](https://github.com/kbdfh98uv/Ounce2NX-MKW/blob/427067f/docs/mkw/research/arranque-10-verificacion.md) explica la variación del compilador. Conservo el ZIP generado por Actions sin modificar.

- Verifiqué la huella externa de Actions, las seis entradas del manifiesto y los tres segmentos del NSO del runtime. En una prueba local con las tablas de funciones del binario descargado, el cargador de host colocó los parches en memoria y comprobó el destino de los 18 saltos reubicados. Los once saltos de trabajadores y las 195 instrucciones del bloque coincidieron con una codificación independiente.
- Ejecuté en Unicorn el control de perfil del NSO de referencia con las cabeceras privadas y datos de inicialización reconstruidos para esa compilación. Aceptó dos configuraciones válidas y rechazó 26 alteraciones. La verificación independiente del lanzador en C aceptó dos perfiles y rechazó trece casos, incluidos el perfil del noveno arranque y los de `246c583`, `51f9a8c` y `427067f`.
- El ensayo de video ejecutó instrucciones del NSO de Actions con servicios simulados. El cargador detectó 77 de 97 entradas de decodificación, validó las alternativas presentes y rechazó 33 conjuntos incompletos. El ensayo de gráficos instaló 101 enlaces y verificó las rutas de comandos diferidos y constantes de cómputo sobre memoria de prueba.
- Regeneré los metadatos NPDM y NACP. Coincidieron el identificador de aplicación, el propietario de la partida y el grupo de presencia del título experimental. La prueba se detuvo antes de empaquetar o firmar. Conservar el identificador implica reutilizar la partida existente.
- En una carpeta temporal usé los seis archivos originales del ExeFS, dos archivos sintéticos de RomFS y un marcador de prueba para el instalador. El control de lectura conservó las huellas y fechas de modificación de los doce archivos de la tarjeta simulada. Rechazó por separado cambios del mismo tamaño en `game.ini`, MAIN, la parte de RomFS, su manifiesto y el marcador del instalador. No se escribió en una tarjeta física.

### Registro de la revisión compilada

El script de compilación local omitía `workers.inc` y `first-boot.inc` al buscar el último commit que cambió el runtime. En un checkout completo atribuyó el nuevo NSO a `3b7a503`. La corrección incluye ambos archivos y registra `56ecbe4` con ese mismo NSO. Una prueba independiente comprueba el estado de cada archivo antes y después de añadirlo al índice y después del commit. Un cambio exclusivo de `game.ini` mantiene la revisión de las fuentes compiladas. La comprobación de paquetes sigue usando el commit completo del ZIP.

## Cómo repetir las comprobaciones

Desde la raíz del repositorio, con devkitA64, un compilador C de host, las dependencias de la [compilación de MKW](../../../.github/workflows/mkw-first-boot.yml) y Unicorn 2.1.4. Los ejemplos suponen que `EXEFS` apunta al directorio original y `BUNDLE` al ZIP ya extraído para el checkout actual. Todos los datos privados se mantienen fuera del repositorio.

~~~bash
make check-public check-cave
python3 -m unittest discover -s tests/profile -p 'test_*.py'
bash tests/memory/run.sh
python3 -I scripts/mkw_exefs_audit.py "$EXEFS" --profile games/mario-kart-world
python3 -I tests/profile/verify_mkw_workers.py "$EXEFS" --bundle "$BUNDLE" --stress
python3 -I tests/profile/verify_mkw_decoder.py "$EXEFS"
python3 -I tests/profile/verify_mkw_deferred.py "$EXEFS"
~~~

Para probar el verificador actual con la opción `--bundle` se usa el ZIP de su mismo commit. Sin esa opción se genera el perfil revisado del checkout. En ambos casos, el lector INI y el código de parches de producción preparan la imagen de MAIN en memoria. El verificador utiliza direcciones de prueba para el bloque añadido y los servicios. El ensayo automatizado comprueba el plan y las rutas de trabajo, sin inicializar el sistema operativo de la consola. Los controles puntuales sobre direcciones internas del NSO de referencia son específicos de ese binario.

El [procedimiento de preparación](../../../games/mario-kart-world/README.md#check-the-staged-files-without-writing-to-the-card) describe el control de una instalación preparada. El modo sin inventario gráfico solo comprueba la carga.

## Riesgos que siguen abiertos

- El octavo arranque llegó al límite de 96 hilos con 3.144 MiB usados, 140 MiB libres y 46 MiB recuperados. La adaptación ahorra tres solicitudes de creación por cada grupo aplicable. La simultaneidad de los grupos y los demás hilos activos determina el máximo real. El límite del sistema permanece en 96.
- El noveno arranque terminó con 447 MiB usados en una etapa anterior. Esa cifra no permite calcular el margen de memoria de etapas posteriores. Las tres texturas de ventana de 3840 × 2160 ocupaban 95 MiB.
- El catálogo contiene 731 nombres NVN, con 137 entradas de Switch 2 implementadas como sustitutos, 33 ignoradas, ocho comandos incompatibles y una entrada sin resolver. Las referencias estáticas por sí solas no determinan qué funciones ejecuta la escena inicial.
- Faltan la imagen RomFS original de seis partes, el paquete real de shaders de la instalación y el NSP terminado. Los datos disponibles permiten probar el ExeFS original y preparar el runtime. La cobertura gráfica completa y el estado de la tarjeta de la consola permanecen sin verificar.
- Un contador de fotogramas puede avanzar por el lanzador o el diagnóstico. El primer fotograma del juego requiere evidencia de dibujo del invitado, presentación de la superficie y contenido visible. La partida guardada, el comportamiento real de Horizon y la ejecución en GPU siguen sin confirmar.

## Referencias

- [Análisis técnico del motor y pruebas reproducibles](native-core-budget.md)
- [Estado de preparación y límites del control de arranque](tenth-boot-readiness.md)
- [Código de la adaptación](../../../games/mario-kart-world/versions/917504/asm/01-native-core-budget.s)
- [Verificador con el ExeFS original](../../../tests/profile/verify_mkw_workers.py)
- [Paquete anterior usado para reproducir la saturación](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/49620224238)
