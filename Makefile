# Atajos del proyecto BoliviaDistribucion (requiere make; en Windows sin make use bd.ps1)
PY ?= .venv/Scripts/python.exe
BD = $(PY) scripts/bd.py

.PHONY: arriba abajo limpiar datos restablecer pruebas-completas verificar estado caida-beni caida-oruro recuperar transparencia pruebas-2pc pruebas-autonomia pruebas-replicacion estres pruebas-api

arriba:              ; $(BD) arriba
abajo:               ; $(BD) abajo
limpiar:             ; $(BD) limpiar
datos:               ; $(BD) datos
restablecer:         ; $(BD) restablecer
pruebas-completas:   ; $(BD) pruebas-completas
verificar:           ; $(BD) verificar
estado:              ; $(BD) estado
caida-beni:          ; $(BD) caida 6 --modo stop
caida-oruro:         ; $(BD) caida 5 --modo red
recuperar:           ; $(BD) recuperar
transparencia:       ; $(BD) transparencia
pruebas-2pc:         ; $(BD) pruebas-2pc
pruebas-autonomia:   ; $(BD) pruebas-autonomia
pruebas-replicacion: ; $(BD) pruebas-replicacion
estres:              ; $(BD) estres
pruebas-api:         ; $(BD) pruebas-api
