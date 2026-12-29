-- Przyciski odtwarzacza na telewizorze (serwer: telewizor.py). Uklad i klawisze jak w odtwarzaczu BAKAJ w przegladarce:
-- OK pauza, lewo/prawo przewija, gora/dol pokazuje przyciski, Wstecz konczy film.
require 'mp.msg'
local assdraw = require 'mp.assdraw'
local ov = mp.create_osd_overlay('ass-events')
ov.res_x, ov.res_y = 1920, 1080
local D, T = {}, {}
local osd, fok, menu, cel = false, 'graj', nil, nil
local zgas, skok, prop = nil, nil, 'dop'
local rysuj
local FIOLET, ROZ, BIALY, CZARNY = 'E24D9B', 'B469FF', 'FFFFFF', '140A14' -- BGR

local function gp(n, d) return mp.get_property_native(n, d) end
local function dl() return gp('duration') or D.dlugosc or 0 end
local function poz() return cel or gp('time-pos') or 0 end
local function czas(s)
    s = math.max(0, math.floor(s))
    local h, m = math.floor(s / 3600), math.floor(s % 3600 / 60)
    return h > 0 and string.format('%d:%02d:%02d', h, m, s % 60) or string.format('%d:%02d', m, s % 60)
end
local function znaki(s) return select(2, s:gsub('[^\128-\191]', '')) end
local function skroc(s, n)
    if znaki(s) <= n then return s end
    local o, i = {}, 0
    for z in s:gmatch('[%z\1-\127\194-\244][\128-\191]*') do i = i + 1; if i >= n then break end; o[#o + 1] = z end
    return table.concat(o) .. '…'
end

-- ---------- rysowanie ----------
local linie
local function kszt(kolor, alfa, f, obw, obwk)
    local a = assdraw.ass_new()
    a:append(string.format('{\\an7\\pos(0,0)\\shad0\\bord%g\\3c&H%s&\\1c&H%s&\\1a&H%02X&\\3a&H00&\\p4}', obw or 0, obwk or kolor, kolor, alfa))
    f(a)
    a:append('{\\p0}')
    linie[#linie + 1] = a.text
end
local function ram(x, y, w, h, r, kolor, alfa, obw, obwk)
    kszt(kolor, alfa, function(a) a:round_rect_cw(x, y, x + w, y + h, r) end, obw, obwk)
end
local function tekst(x, y, s, roz, an, kolor, gruby)
    s = tostring(s):gsub('\\', '\\\226\129\160'):gsub('{', '\\{'):gsub('\n', ' ')
    linie[#linie + 1] = string.format('{\\an%d\\pos(%g,%g)\\fnsans-serif\\fs%d\\b%d\\bord0\\shad0\\1c&H%s&}%s', an, x, y, roz, gruby and 1 or 0, kolor or BIALY, s)
end
local function wielok(k, ...)
    local w = { ... }
    kszt(k, 0, function(a) for _, p in ipairs(w) do a:move_to(p[1], p[2]); for i = 3, #p, 2 do a:line_to(p[i], p[i + 1]) end end end)
end
-- Ikony: srodek w (x,y), wysokosc okolo 26.
local IK = {
    graj = function(x, y, k) wielok(k, { x - 9, y - 13, x + 13, y, x - 9, y + 13 }) end,
    pauza = function(x, y, k) wielok(k, { x - 10, y - 13, x - 3, y - 13, x - 3, y + 13, x - 10, y + 13 }, { x + 3, y - 13, x + 10, y - 13, x + 10, y + 13, x + 3, y + 13 }) end,
    stop = function(x, y, k) wielok(k, { x - 11, y - 11, x + 11, y - 11, x + 11, y + 11, x - 11, y + 11 }) end,
    tyl = function(x, y, k) wielok(k, { x, y - 11, x - 15, y, x, y + 11 }, { x + 15, y - 11, x, y, x + 15, y + 11 }) end,
    przod = function(x, y, k) wielok(k, { x - 15, y - 11, x, y, x - 15, y + 11 }, { x, y - 11, x + 15, y, x, y + 11 }) end,
    pop = function(x, y, k) wielok(k, { x - 12, y - 12, x - 8, y - 12, x - 8, y + 12, x - 12, y + 12 }, { x + 12, y - 12, x - 6, y, x + 12, y + 12 }) end,
    nast = function(x, y, k) wielok(k, { x + 8, y - 12, x + 12, y - 12, x + 12, y + 12, x + 8, y + 12 }, { x - 12, y - 12, x + 6, y, x - 12, y + 12 }) end,
    wroc = function(x, y, k) wielok(k, { x - 15, y, x - 3, y - 12, x - 3, y - 3, x + 15, y - 3, x + 15, y + 3, x - 3, y + 3, x - 3, y + 12 }) end,
    serce = function(x, y, k)
        kszt(k, 0, function(a)
            a:move_to(x, y + 13)
            a:bezier_curve(x - 9, y + 6, x - 15, y + 1, x - 15, y - 5)
            a:bezier_curve(x - 15, y - 14, x - 3, y - 14, x, y - 6)
            a:bezier_curve(x + 3, y - 14, x + 15, y - 14, x + 15, y - 5)
            a:bezier_curve(x + 15, y + 1, x + 9, y + 6, x, y + 13)
        end)
    end,
}

-- ---------- dzialania ----------
local function pokaz(f)
    if f then fok = f elseif not osd then fok = 'graj' end
    osd = true
    if zgas then zgas:kill() end
    zgas = mp.add_timeout(5, function() if not gp('pause') and not menu then osd = false end; rysuj() end)
    rysuj()
end
local function pauza() mp.commandv('cycle', 'pause'); pokaz() end
local function koniec() mp.commandv('quit') end
-- Kilka nacisniec z rzedu sumuje sie w jeden skok.
local function przewin(s)
    if dl() <= 0 then return end
    cel = math.min(math.max(0, poz() + s), math.max(0, dl() - 2))
    pokaz(osd and fok or 'suw')
    if skok then skok:kill() end
    local c = cel
    skok = mp.add_timeout(.55, function()
        
        mp.commandv('seek', string.format('%.2f', c), (gp('width') or 0) > 2000 and 'absolute+keyframes' or 'absolute+exact')
        mp.add_timeout(.4, function() if cel == c then cel = nil end; rysuj() end)
    end)
end
local function otworz(t, l, wroc)
    menu = { t = t, l = l, i = 1, wroc = wroc }
    for i, p in ipairs(l) do if p[2] then menu.i = i end end
    pokaz(fok)
end
local function dzwiek_od_nowa(oryg)
    local a = gp('aid')
    mp.set_property('audio-spdif', oryg and D.dolby or '')
    mp.set_property('aid', 'no')
    if a then mp.set_property_native('aid', a) end
end
local function tempo(v)
    local byl = gp('speed')
    if D.oryginalne and (v == 1) ~= (byl == 1) then dzwiek_od_nowa(v == 1) end
    mp.set_property_number('speed', v)
end
local function m_napisy()
    local a, l = gp('sid'), { { T.wyl, not gp('sid'), function() mp.set_property('sid', 'no') end } }
    for _, s in ipairs(D.napisy) do l[#l + 1] = { s.nazwa, a == s.tid, function() mp.set_property_number('sid', s.tid) end } end
    otworz(T.nap, l)
end
local function m_dzwiek()
    local a, l = gp('aid'), {}
    for _, s in ipairs(D.audio) do l[#l + 1] = { s.nazwa, a == s.tid, function() mp.set_property_number('aid', s.tid) end } end
    otworz(T.aud, l)
end
local m_ustaw
local function m_tempo()
    local l = {}
    for _, v in ipairs { .5, .75, 1, 1.25, 1.5, 2 } do l[#l + 1] = { tostring(v):gsub('%.0$', '') .. '×', math.abs(gp('speed') - v) < .01, function() tempo(v) end } end
    otworz(T.pred, l, m_ustaw)
end
local function m_prop()
    local l = {}
    for _, k in ipairs { 'dop', 'wyp', 'roz' } do
        l[#l + 1] = { T[k], prop == k, function()
            prop = k
            mp.set_property_number('panscan', k == 'wyp' and 1 or 0)
            mp.set_property('keepaspect', k == 'roz' and 'no' or 'yes')
        end }
    end
    otworz(T.prop, l, m_ustaw)
end
local function m_wyj()
    local function u(o) return function() dzwiek_od_nowa(o and gp('speed') == 1); mp.commandv('script-message', 'bakaj', 'dzwiek', o and 'oryginalne' or 'stereo') end end
    otworz(T.wyj, { { T.oryg, D.oryginalne, u(true) }, { T.ster, not D.oryginalne, u(false) } }, m_ustaw)
end
m_ustaw = function()
    local l = { { T.pred .. ': ' .. tostring(gp('speed')):gsub('%.0+$', '') .. '×', false, m_tempo }, { T.prop .. ': ' .. T[prop], false, m_prop } }
    if D.dolby ~= '' then l[#l + 1] = { T.wyj .. ': ' .. (D.oryginalne and T.oryg or T.ster), false, m_wyj } end
    otworz(T.ust, l)
end
local function msg(k) return function() mp.commandv('script-message', 'bakaj', k); pokaz() end end
local function guziki()
    local l, p = {}, {}
    if D.poprzedni then l[#l + 1] = { 'pop', 'pop', nil, msg('poprzedni') } end
    l[#l + 1] = { 'tyl', 'tyl', '10', function() przewin(-10) end }
    l[#l + 1] = { 'graj', gp('pause') and 'graj' or 'pauza', nil, pauza }
    l[#l + 1] = { 'przod', 'przod', '30', function() przewin(30) end }
    if D.nastepny then l[#l + 1] = { 'nast', 'nast', nil, msg('nastepny') } end
    l[#l + 1] = { 'stop', 'stop', nil, koniec }
    p[#p + 1] = { 'ulub', 'serce', D.ulubiony and T.ulub1 or T.ulub, msg('ulubiony') }
    if #(D.napisy or {}) > 0 then p[#p + 1] = { 'nap', nil, T.nap, m_napisy } end
    if #(D.audio or {}) > 0 then p[#p + 1] = { 'aud', nil, T.aud, m_dzwiek } end
    p[#p + 1] = { 'ust', nil, T.ust, m_ustaw }
    return l, p
end

-- ---------- ekran ----------
local function guzik(x, y, g, jest)
    local w = 44 + (g[2] and 30 or 0) + (g[3] and znaki(g[3]) * 16 or 0) + (g[2] and g[3] and 14 or 0)
    if g.miara then return w end
    local k = jest and CZARNY or BIALY
    ram(x, y, w, 62, 12, jest and BIALY or '2A1628', jest and 0 or 0x40, jest and 5 or 1.5, jest and FIOLET or '6B5566')
    local sx = x + 22
    if g[2] then IK[g[2]](sx + 15, y + 31, g[1] == 'ulub' and D.ulubiony and ROZ or k); sx = sx + 44 end
    if g[3] then tekst(g[2] and sx or x + w / 2, y + 31, g[3], 29, g[2] and 4 or 5, k, true) end
    return w
end
local function maluj()
    linie = {}
    if T.nap and osd and not menu then
        for i = 0, 11 do
            local a = math.floor(255 - (i + 1) * 17)
            kszt('000000', a, function(d) d:rect_cw(0, 780 + i * 25, 1920, 805 + i * 25) end)
            if i < 8 then kszt('000000', math.floor(80 + i * 22), function(d) d:rect_cw(0, i * 20, 1920, 20 + i * 20) end) end
        end
        guzik(60, 40, { 'gora', 'wroc' }, fok == 'gora')
        tekst(160, D.pod ~= '' and 40 or 52, skroc(D.tytul, 60), 42, 7, BIALY, true)
        if D.pod ~= '' then tekst(160, 86, skroc(D.pod, 90), 28, 7, 'D8CCD6') end
        tekst(1860, 48, os.date('%H:%M'), 40, 9, BIALY)
        local d, p = dl(), poz()
        local u = d > 0 and math.min(1, p / d) or 0
        ram(60, 900, 1800, 10, 5, 'FFFFFF', 0xB0)
        if u > 0 then ram(60, 900, math.max(10, 1800 * u), 10, 5, ROZ, 0) end
        local r = fok == 'suw' and 17 or 11
        ram(60 + 1800 * u - r, 905 - r, 2 * r, 2 * r, r, BIALY, 0, fok == 'suw' and 5 or 0, FIOLET)
        tekst(60, 926, czas(p), 30, 7)
        if d > 0 then tekst(1860, 926, '-' .. czas(d - p) .. ' · ' .. T.koniec .. ': ' .. os.date('%H:%M', os.time() + math.floor((d - p) / (gp('speed') or 1))), 30, 9) end
        local l, pr = guziki()
        local x = 60
        for _, g in ipairs(l) do x = x + guzik(x, 984, g, fok == g[1]) + 16 end
        x = 1860
        for i = #pr, 1, -1 do pr[i].miara = true; x = x - guzik(0, 0, pr[i]); pr[i].miara = nil; guzik(x, 984, pr[i], fok == pr[i][1]); x = x - 16 end
    end
    if menu then
        local n = math.min(9, #menu.l)
        local od = math.max(0, math.min(menu.i - 5, #menu.l - n))
        local h, w = 110 + n * 72, 980
        local x, y = (1920 - w) / 2, (1080 - h) / 2
        ram(x, y, w, h, 22, '2A1024', 0x08, 2, '6B3F60')
        tekst(x + 40, y + 26, menu.t, 40, 7, BIALY, true)
        for i = 1, n do
            local p, yy = menu.l[od + i], y + 88 + (i - 1) * 72
            local jest = od + i == menu.i
            if jest then ram(x + 24, yy, w - 48, 64, 12, BIALY, 0, 4, FIOLET) end
            tekst(x + 48, yy + 32, skroc(p[1], 54), 32, 4, jest and CZARNY or BIALY, p[2])
            if p[2] then ram(x + w - 80, yy + 22, 20, 20, 10, ROZ, 0) end
        end
    end
    if T.wczyt and not menu and (gp('idle-active') or gp('paused-for-cache') or gp('time-pos') == nil) then tekst(960, 540, T.wczyt, 44, 5, BIALY, true) end
    ov.data = table.concat(linie, '\n')
    ov:update()
end

-- Blad w rysowaniu nie moze odebrac pilotowi klawiszy.
rysuj = function()
    local ok, b = pcall(maluj)
    if not ok then mp.msg.error('ekran: ' .. tostring(b)) end
end

-- ---------- pilot ----------
local function klawisz(k)
    if not T.nap then if k == 'WSTECZ' then koniec() end return end
    if menu then
        local m = menu
        if k == 'UP' then m.i = m.i > 1 and m.i - 1 or #m.l elseif k == 'DOWN' then m.i = m.i < #m.l and m.i + 1 or 1
        elseif k == 'ENTER' then menu = nil; m.l[m.i][3]()
        elseif k == 'WSTECZ' then menu = nil; if m.wroc then m.wroc() end end
        return pokaz(fok)
    end
    if k == 'WSTECZ' then return koniec() end
    if k == 'ENTER' then
        if not osd or fok == 'suw' then return pauza() end
        if fok == 'gora' then return koniec() end
        local l, p = guziki()
        for _, t in ipairs { l, p } do for _, g in ipairs(t) do if g[1] == fok then return g[4](), not menu and pokaz(fok) end end end
        return pauza()
    end
    local pion = k == 'UP' or k == 'DOWN'
    if not osd then if pion then return pokaz('graj') end return przewin(k == 'RIGHT' and 30 or -10) end
    if fok == 'suw' then
        if pion then return pokaz(k == 'UP' and 'gora' or 'graj') end
        return przewin(k == 'RIGHT' and 30 or -10)
    end
    if fok == 'gora' then return pokaz(k == 'DOWN' and 'suw' or 'gora') end
    if pion then return pokaz(k == 'UP' and 'suw' or fok) end
    local l, p = guziki()
    for _, g in ipairs(p) do l[#l + 1] = g end
    for i, g in ipairs(l) do if g[1] == fok then return pokaz((l[i + (k == 'RIGHT' and 1 or -1)] or g)[1]) end end
    pokaz('graj')
end
local function wiaz(kl, k, powt) for _, n in ipairs(kl) do mp.add_forced_key_binding(n, 'b_' .. n, type(k) == 'function' and k or function()
    local ok, b = pcall(klawisz, k)
    if not ok then mp.msg.error('klawisz: ' .. tostring(b)); menu = nil; if k == 'WSTECZ' then koniec() end end
end, { repeatable = powt or false }) end end
for _, k in ipairs { 'UP', 'DOWN', 'LEFT', 'RIGHT' } do wiaz({ k }, k, true) end
wiaz({ 'ENTER', 'KP_ENTER' }, 'ENTER')
wiaz({ 'ESC', 'GO_BACK', 'BS' }, 'WSTECZ')
wiaz({ 'STOP' }, koniec)
wiaz({ 'SPACE', 'PLAYPAUSE' }, pauza)
wiaz({ 'PLAY', 'PLAYONLY' }, function() mp.set_property_bool('pause', false); pokaz() end)
wiaz({ 'PAUSE', 'PAUSEONLY' }, function() mp.set_property_bool('pause', true); pokaz() end)
wiaz({ 'REWIND' }, function() przewin(-10) end, true)
wiaz({ 'FORWARD' }, function() przewin(30) end, true)

mp.observe_property('user-data/bakaj', 'native', function(_, d)
    if not d then return end
    local nowy = d.id ~= D.id
    D, T = d, d.t
    if nowy then menu, cel = nil, nil; pokaz('graj') else rysuj() end
end)
for _, w in ipairs { 'pause', 'paused-for-cache', 'idle-active', 'aid', 'sid' } do mp.observe_property(w, 'native', function() rysuj() end) end
mp.register_event('playback-restart', function() rysuj() end)
mp.add_periodic_timer(.5, function() if osd and not menu then rysuj() end end)
