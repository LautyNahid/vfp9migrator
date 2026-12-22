* Modulo con features riesgosas de VFP 9
PROCEDURE sync_external
    DECLARE INTEGER GetTickCount IN kernel32.dll
    lnConn = SQLSTRINGCONNECT("Driver=SQL Server")
    SQLEXEC(lnConn, "SELECT * FROM orders", "crsOrders")
    loExcel = CREATEOBJECT("Excel.Application")
    lcField = "total_amount"
    lnVal = &lcField.
    lnEval = EVALUATE("1 + 2")
    EXECSCRIPT("RETURN 42")
ENDPROC
