"""Angielska wersja strony: tekst po pierwszym skrypcie tez musi byc przetlumaczony."""
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'panel'))
import jezyk


class Strona(unittest.TestCase):
    def test_html_miedzy_skryptami(self):
        t = jezyk.przetlumacz("<h1>Pulpit</h1><script>\nx='Pulpit'</script><h1>Pulpit</h1><b title=\"Karta sieciowa\"></b><script id=\"a\">y='Pulpit';z='<i>Pulpit</i>'</script>")
        d = jezyk.HTML['Pulpit']
        self.assertEqual(t.count('<h1>%s</h1>' % d), 2)
        self.assertIn('title="%s"' % jezyk.HTML['Karta sieciowa'], t)
        self.assertIn("x='%s'" % d, t)
        self.assertIn("'<i>Pulpit</i>'", t)

    def test_menu(self):
        with open(jezyk.__file__.replace('jezyk.py', 'panel.html'), encoding='utf-8') as f:
            t = jezyk.przetlumacz(f.read())
        menu = t[t.index('<nav aria-label'):t.index('</nav>')]
        for pl in ('Pulpit', 'Biblioteka filmów', 'Szukaj filmów', 'Karta sieciowa', 'Ustawienia'):
            self.assertNotIn(pl, menu)


if __name__ == '__main__':
    unittest.main()
