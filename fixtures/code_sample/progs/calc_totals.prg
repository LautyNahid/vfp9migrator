NOTE Modulo de calculos financieros
#INCLUDE missing_defs.h

FUNCTION calc_tax(tnAmount)
    LOCAL lnTax
    IF tnAmount > 0 AND tnAmount < 100000
        lnTax = tnAmount * ;
            0.21
    ELSE
        lnTax = 0
    ENDIF
    RETURN apply_discount(lnTax, 0.05)
ENDFUNC

FUNCTION apply_discount(tnValue, tnRate)
    RETURN ROUND(tnValue * (1 - tnRate), 2)
ENDFUNC

DEFINE CLASS OrderCalculator AS Custom
    PROCEDURE Compute(tnSubtotal)
        LOCAL lnIdx
        FOR lnIdx = 1 TO 3
            tnSubtotal = tnSubtotal + 1
        ENDFOR
        RETURN tnSubtotal
    ENDPROC
    HIDDEN FUNCTION ValidateAmount(tnAmount)
        RETURN tnAmount >= 0
    ENDFUNC
ENDDEFINE
