"""Install a second numerical service for BSIM4v5 only.
Per-worker KLU stays on CPU. The measured interval includes service startup
and orderly shutdown. Retry a failed transaction with the original model."""
def configure(c):
 def edit(a,b):c.edit(a,b)
 edit("   env.update(H2_ROUTE=route)","   env.update(H2_ROUTE=route)")
 edit("  if cards:\n   env.update(H2_ROUTE=route)",'''  mb=env.get('H2_VECTOR')=='3'
  if mb:
   path=str(Path(tmp)/'mail')
   fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_RDWR,0o600)
   os.ftruncate(fd,clients*320*1024);os.close(fd)
   env.update(H2_MAIL=path)
   result.update(service=svc.name,service_sha=sha(svc))
  if cards or mb:
   env.update(H2_ROUTE=route)''')
 edit("   proc=sp.Popen([str(svc),'online-only',tmp,str(cards),str(clients),'0',str(cores[0]),'4'],stdin=sp.PIPE",
      """   args=[str(svc),'batch',tmp,str(cards),str(clients),str(dest/'service.bin'),str(cores[0]),str(len(cores))]
   proc=sp.Popen(args,stdin=sp.PIPE""")
 edit('    if cards:\n     local.update(H2_SLOT=',"""    if mb:local.update(H2_MAILBOX=str(k))
    elif cards:
     local.update(H2_SLOT=""")
 edit("     key=f'test_{j+1:03d}'","     key=f'test_{j+1:03d}'\n     if mb:local.update(H2_CASE=str(j+1))")
 edit("if 'H2_GUESS'in local or cards or", "if 'H2_GUESS'in local or cards or mb or")
 edit("'H2_DEVICE_ENABLE','H2_FAST_MODEL','H2_VECTOR'", "'H2_DEVICE_ENABLE','H2_FAST_MODEL','H2_VECTOR','H2_MAILBOX','H2_MAIL','H2_CASE'")
 edit('if p.returncode in (1,97)','if p.returncode in (1,95,97)')
 edit('     try:proc.wait(timeout=30)\n     except sp.TimeoutExpired:proc.kill();proc.wait();raise',"""     killer=threading.Timer(30,proc.kill)
     killer.start()
     try:proc.wait()
     finally:killer.cancel();killer.join()""")
 edit("  log=(dest/f", "  log=(dest/f")
 if "('Total analysis time " in c.s:
  edit("('Total analysis time \\(seconds\\)'", "(r'Total analysis time \\(seconds\\)'")
 exec(compile(c.s,'online-mos5','exec'),vars(c))
