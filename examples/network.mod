set V;
set E within V cross V;
param N_t, integer, >= 0;
param distance{E}, >= 0;

check: N_t = card(V);

var dummy >= 0;
minimize objective: dummy;
end;
