import sys, os
sys.path.insert(0, os.getcwd())
sys.argv = ["app", "teste/usuario_A.pdf", "teste/usuario_B.pdf"]
import app
from tkinter import filedialog, messagebox
filedialog.asksaveasfilename = lambda **k: os.path.abspath("teste/gui_corrigido.pdf")
messagebox.askyesno = lambda *a, **k: False
w = app.App()
def p1():
    w.var_destacar.set(True); w._corrigir(); w.after(2500, p2)
def p2():
    print("tabela:", [w.tabela.item(i)["values"][4:] for i in w.tabela.get_children()])
    print("status:", w.var_status.get())
    from PIL import ImageGrab
    w.update(); x, y = w.winfo_rootx(), w.winfo_rooty()
    ImageGrab.grab((x, y, x + int(w.winfo_width()*1.5), y + int(w.winfo_height()*1.5))).save("teste/gui2.png")
    w.destroy()
w.after(500, p1); w.mainloop()
