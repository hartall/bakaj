# Panel mediow: zapisuje do dziennika systemu polecenia wpisane w terminalu (bash).
# Polecenie zaczete spacja nie jest zapisywane. Hasla podane wprost sa zastepowane gwiazdkami.
case $- in *i*) ;; *) return ;; esac
[ -n "${BASH_VERSION:-}" ] || return
[ -z "${_panel_nr+x}" ] || return
_panel_nr=
_panel_zapisz() {
    local kod=$? h nr
    h=$(HISTTIMEFORMAT= builtin history 1)
    [[ $h =~ ^[[:space:]]*([0-9]+)[*]?[[:space:]]+(.*)$ ]] || { _panel_nr=${_panel_nr:-0}; return $kod; }
    nr=${BASH_REMATCH[1]}; h=${BASH_REMATCH[2]}
    if [ -n "$_panel_nr" ] && [ "$nr" != "$_panel_nr" ]; then
        ( printf '%s\t%s\t%s\t%s' "$(id -un)" "${SSH_CLIENT%% *}" "$kod" "${h:0:2000}" | tr '\n' ' ' \
            | sed -E 's#(://[^/ :@]+:)[^@ ]+@#\1***@#g; s/((pass(word|wd)?|haslo|token|secret|api[-_]?key)["'"'"']?[ ]*[=: ][ ]*["'"'"']?)[^ "'"'"']+/\1***/Ig' \
            | logger -t panel-komenda & ) >/dev/null 2>&1
    fi
    _panel_nr=$nr
    return $kod
}
PROMPT_COMMAND=(_panel_zapisz "${PROMPT_COMMAND[@]}")
