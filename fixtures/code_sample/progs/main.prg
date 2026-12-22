* Programa principal del fixture sintetico
#INCLUDE ../include/app_const.h
SET PROCEDURE TO calc_totals ADDITIVE
DO init_app
USE orders IN 0 SHARED
lnTotal = calc_tax(100.00)
DO FORM frm_orders
REPORT FORM rpt_invoice PREVIEW

PROCEDURE init_app
    LOCAL lcStatus
    lcStatus = "OK" && comentario inline que no es macro
    IF NOT EMPTY(lcStatus)
        DO legacy_io
    ENDIF
ENDPROC
