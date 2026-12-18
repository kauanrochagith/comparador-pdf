import sys, os
sys.path.insert(0, os.getcwd())
sys.argv = ["app", "teste/a.pdf", "teste/b.pdf"]
import app
w = app.App()
def passo1():
    w._comparar()
    w.after(1500, passo2)
def passo2():
    print("linhas na tabela:", len(w.tabela.get_children()), "| resumo:", w.lbl_resumo.cget("text"))
    print("salvar habilitado:", str(w.btn_salvar.cget("state")))
    try:
        from PIL import ImageGrab
        w.update(); x, y = w.winfo_rootx(), w.winfo_rooty()
        ImageGrab.grab((x, y, x + w.winfo_width(), y + w.winfo_height())).save("teste/gui.png")
    except Exception as e:
        print("sem print:", e)
    w.destroy()
w.after(500, passo1)
w.mainloop()
