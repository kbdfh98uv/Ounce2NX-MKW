# Mario Kart World 1.8.0 en Switch V1

## ¿Está garantizado el décimo arranque?

**No.** Las pruebas comprueban rutas concretas de inicialización y sincronización. Ninguna ejecuta el juego completo sobre Horizon y la GPU de una Switch V1.

La revisión de referencia [3b7a503](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/3b7a5031f02d56be7f61865f01b6007c180c73cc) corrige dos fallos adicionales reproducidos con las instrucciones del juego. La última evidencia física sigue siendo el noveno arranque. Quedan abiertos el máximo de hilos vivos, el consumo de memoria bajo carga y la aparición de una imagen del juego en pantalla.

El paquete experimental de GitHub Actions contiene el runtime ARM64 y su perfil de referencia. El conjunto tiene **19 parches y 169 instrucciones en el bloque de código añadido**. Mantener juntos el runtime y el perfil. Las versiones anteriores tienen disposiciones distintas y el cargador comprueba esa correspondencia. El ZIP carece del juego, las claves y el instalador NSP.

## Identidad de la compilación analizada

| Dato | Valor |
| --- | --- |
| Revisión | `3b7a5031f02d56be7f61865f01b6007c180c73cc` |
| Versión | 1.8.0, actualización 917504 |
| Runtime de Actions | `4736814ea159c0e7` |
| Compilador de shaders del proyecto | `cb4b40da7dfd5490` |
| SHA-256 del [ZIP de referencia](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/49456222629/artifacts/16839959891) | `4a6458241fce0992a13b3655bbde7640d1da27cc5907ddc60f8a5c0cc99f6505` |
| SHA-256 de `o2n-game.nso` | `6d2b8590dba86bc02163c628f2e6a0fb745c72562fc6f226c0e04a6cf58fd2c2` |
| SHA-256 de `game.ini` | `5aef1f43d341fc5c799cb0d68a38912ce5569fc9dab0e9b1091303027f3a78d5` |

Estos identificadores corresponden a la revisión analizada. Los cambios de pruebas y documentación posteriores generan un nuevo commit. Cada ZIP incluye su propio `COMMIT`, `TOOLCHAIN`, `UAM_ID` y `SHA256SUMS`. El verificador exige que el checkout coincida con el commit completo del paquete. Los artefactos de Actions tienen vencimiento.

Compilé el runtime desde cero y verifiqué la arquitectura AArch64, el enlace sin símbolos pendientes y el mapa de bibliotecas. Usé devkitA64 r29.2-1, libnx 4.12.0-1, deko3d 0.5.0-1 y switch-tools 1.13.1-1. Comparé el NSO descomprimido de Actions con la compilación local tras igualar el orden de objetos de libvpx. Coincidieron el código ejecutable y los datos mutables. En los datos de solo lectura cambiaron la nota de compilación y un byte de `selftest_fsh.dksh`, usado por la prueba de rendimiento con diagnósticos activados. En la investigación previa al candidato, variar el llenado inicial de la memoria del compilador estándar reprodujo ambas variantes. El registro del noveno arranque tenía los diagnósticos desactivados. La entrega conserva el ZIP de Actions sin modificar.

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

Los grupos reducidos reservan 64 posiciones por participante dentro de la asignación original de la tabla. El coste adicional es de 1.536 o 2.048 bytes por grupo antes del redondeo del asignador. La capacidad cubre las 54 entregas pendientes que podían alojar simultáneamente seis destinos originales. Una acumulación sostenida por encima de la capacidad nueva sigue siendo posible. Se verificaron la vuelta del índice, las zonas de control alrededor de la asignación y el orden de parada y liberación. El código del destructor se ejecutó con servicios del sistema y liberaciones interceptados.

## Resultados automatizados

| Prueba | Resultado |
| --- | --- |
| ExeFS privado de la actualización 917504 | Cinco módulos, 15 segmentos y 19 instrucciones originales coincidentes |
| Reescritura para Cortex-A57 | 14.412.728 instrucciones analizadas entre los cinco módulos |
| Perfil público | 123 pruebas aprobadas, incluidas las pruebas de ARM64 con Unicorn |
| Pruebas específicas de MKW | 113 aprobadas con un compilador de host que activa ASan y UBSan en las pruebas C que lo usan. Se solapan con el conjunto anterior |
| Matriz de activación | 1.536 casos de máscaras, 288 del hilo que reparte y seis pruebas de vuelta de las colas |
| Shaders de MAIN | 40 módulos y 45 combinaciones de entrada verificadas en el host |
| Contribución del menú para 1.0.0 | Ninguna de las 11 instrucciones originales coincidió en la misma dirección de 1.8.0 |
| Video | Dos fotogramas VP9 sintéticos, conversión a RGBA/BGRA, errores de creación y eventos de sincronización |

| Matriz de estrés | Ejecuciones | Tareas | Finalizaciones de trabajadores |
| --- | ---: | ---: | ---: |
| Grafos de dependencias y orden de ejecución | 360 | 2.520 | 720 |
| Identidad lógica y tres consultas por reparto | 888 | 6.216 | 1.850 |
| Reutilización del mismo grupo | 216 | 1.512 | 450 |
| Presión comparada con la distribución original | 24 | 420 | 84 |
| Tamaño variable y participantes demorados | 216 | 2.880 | 450 |
| Ráfagas de 54 o 64 tareas en un único destino | 36 | 2.124 | 72 |
| **Total** | **1.740** | **15.672** | **3.626** |

La matriz incluye las 36 ráfagas adicionales y las tres pruebas públicas nuevas del cargador. Las cifras de pruebas incluyen los cambios de verificación posteriores a la revisión de referencia. Las pruebas usan programación cooperativa y cuerpos de tarea sintéticos. Algunas combinaciones de núcleos son deliberadamente más amplias que las permitidas por una sola máscara de afinidad.

La primera versión del ensayo de grafos grandes reservaba pocas entradas para las dependencias terminales. Se corrigió la reserva y se repitió la matriz antes de atribuir las pérdidas a las colas. La comparación de cuatro cargas con el constructor original permitió aislar el fallo.

## Comprobación del paquete y la tarjeta simulada

- Verifiqué la huella externa de Actions, las seis entradas del manifiesto y los tres segmentos del NSO del runtime. En una prueba local con las tablas de funciones del binario descargado, el cargador de host colocó los parches en memoria y comprobó el destino de los 18 saltos reubicados. Los once saltos de trabajadores y las 169 instrucciones del bloque coincidieron con una codificación independiente.
- Ejecuté en Unicorn el control de perfil del NSO de referencia con las cabeceras privadas y datos de inicialización reconstruidos para esa compilación. Aceptó dos configuraciones válidas y rechazó 26 alteraciones. La verificación independiente del lanzador en C aceptó dos perfiles y rechazó doce casos, incluidos el perfil del noveno arranque y los de `246c583` y `51f9a8c`.
- El ensayo de video ejecutó instrucciones del NSO de Actions con servicios simulados. El cargador detectó 77 de 97 entradas de decodificación, validó las alternativas presentes y rechazó 33 conjuntos incompletos. El ensayo de gráficos instaló 101 enlaces y verificó las rutas de comandos diferidos y constantes de cómputo sobre memoria de prueba.
- Regeneré los metadatos NPDM y NACP. Coincidieron el identificador de aplicación, el propietario de la partida y el grupo de presencia del título experimental. La prueba se detuvo antes de empaquetar o firmar. Conservar el identificador implica reutilizar la partida existente.
- En una carpeta temporal usé los seis archivos originales del ExeFS, dos archivos sintéticos de RomFS y un marcador de prueba para el instalador. El control de lectura conservó las huellas y fechas de modificación de los doce archivos de la tarjeta simulada. Rechazó por separado cambios del mismo tamaño en `game.ini`, MAIN, la parte de RomFS, su manifiesto y el marcador del instalador. No se escribió en una tarjeta física.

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

La opción `--bundle` se incorporó después de la compilación de referencia. Para probar el verificador actual se usa el ZIP de su mismo commit. Sin esa opción se genera el perfil revisado del checkout. En ambos casos, el lector INI y el código de parches de producción preparan la imagen de MAIN en memoria. El verificador utiliza direcciones de prueba para el bloque añadido y los servicios. El ensayo automatizado comprueba el plan y las rutas de trabajo, sin inicializar el sistema operativo de la consola. Los controles puntuales sobre direcciones internas del NSO de referencia son específicos de ese binario.

El [procedimiento de preparación](../../../games/mario-kart-world/README.md#check-the-staged-files-without-writing-to-the-card) describe el control de una instalación preparada. El modo sin inventario gráfico solo comprueba la carga.

## Riesgos que siguen abiertos

- El octavo arranque llegó al límite de 96 hilos con 3.144 MiB usados, 140 MiB libres y 46 MiB recuperados. La adaptación ahorra tres solicitudes de creación por cada grupo aplicable. La simultaneidad de los grupos y los demás hilos activos determina el máximo real. El límite del sistema permanece en 96.
- El noveno arranque terminó con 447 MiB usados en una etapa anterior. Esa cifra no permite calcular el margen de memoria de etapas posteriores. Las tres texturas de ventana de 3840 × 2160 ocupaban 95 MiB.
- El catálogo contiene 731 nombres NVN, con 137 entradas de Switch 2 implementadas como sustitutos, 33 ignoradas, ocho comandos incompatibles y una entrada sin resolver. Las referencias estáticas por sí solas no determinan qué funciones ejecuta la escena inicial.
- Faltan la imagen RomFS original de seis partes, el paquete real de shaders de la instalación y el NSP terminado. Los datos disponibles permiten probar el ExeFS original y preparar el runtime. La cobertura gráfica completa y el estado de la tarjeta de la consola permanecen sin verificar.
- Un contador de fotogramas puede avanzar por el lanzador o el diagnóstico. El primer fotograma del juego requiere evidencia de dibujo del invitado, presentación de la superficie y contenido visible. La partida guardada, el comportamiento real de Horizon y la ejecución en GPU siguen sin confirmar.

## Referencias

- [Análisis técnico del motor y pruebas reproducibles](https://github.com/kbdfh98uv/Ounce2NX-MKW/blob/3b7a503/docs/mkw/research/native-core-budget.md)
- [Estado de preparación y límites del control de arranque](https://github.com/kbdfh98uv/Ounce2NX-MKW/blob/3b7a503/docs/mkw/research/tenth-boot-readiness.md)
- [Identidad en GitHub Actions](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/49456222618)
- [Compilación ARM64 en GitHub Actions](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/49456222629)
