# usage: bash slice.sh <print-model skill dir>  (after: uv run buttons.py out)
P=$1; S="layer_height=0.1 initial_layer_print_height=0.15 wall_loops=4 sparse_infill_density=100% sparse_infill_pattern=zig-zag wall_generator=classic resolution=0.004 slice_closing_radius=0.01 precise_outer_wall=1 reduce_crossing_wall=1 max_travel_detour_distance=300 outer_wall_speed=50 inner_wall_speed=80 enable_support=1 support_type=normal(manual) support_interface_top_layers=2 support_interface_bottom_layers=0 support_object_xy_distance=0.3 brim_type=no_brim top_surface_pattern=monotonic elefant_foot_compensation=0.1"
A=(); for k in $S; do A+=(--set "$k"); done
for F in PETG PLA; do Z=0.1; [ $F = PETG ] && Z=0.2
python3 $P/scripts/orca.py slice cli-$F out/plate.3mf --machine "Bambu Lab A1 mini 0.4 nozzle" --process "0.12mm Fine @BBL A1M" --filament "SUNLU $F @BBL A1M" "${A[@]}" --set support_top_z_distance=$Z --set support_bottom_z_distance=$Z > s-$F.log 2>&1 & done; wait; tail -n2 s-PETG.log s-PLA.log
