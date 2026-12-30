# Kia K3 (YD.KOR) Gen3 AVN – reverse-engineering findings

## Platform
- Windows CE (B000FF nk.bin inside BSP.spd), CPU Alchemy Au13xx = **MIPS little-endian** (PE machine 0x166).
- Internal eMMC partitions: DiskA (apps), DiskA2 (MAP.spd → navi resources, 1.08 GB), DiskA3 (user/backup), DiskA4/5.
- `install.exe` / Update button FORMATS DiskA, DiskA2, DiskA4, DiskA5. Never run with modified files.

## Update package (SD root)
- `*.spd.000` = concatenated per-file zlib streams. `*.hdr` = "HACO STDAVN UPGRADE IMAGE" header + file table
  (utf-16 name, md5, compressed offset, usize, csize).
- `install.crc` = CRC32 list of package files only; `install.md5` = 16 bytes. Neither covers `map\`.
- `DFHEI5.dat`: 56-byte header (magic, usize 20,090,316, psize, MD5 of payload) + encrypted payload.

## Runtime map (read directly from \SD_CARD\map)
Config `Navi_sd.inf` (DiskA/application/navi):
- [MAP] HM_LE_3D.hafp, [REGION] .hafr, [HIGHWAY] .hafh, [HAFIMAGE] HM_LE.hafi, [HAFTRAFFIC] .haft,
  [HAFRESTRICT] .hafrd, [ADMIN_FILE_PATH] ADMIN/Admin.bin, [INDEX] KOR_G30/ (Address, Search, Telephone, Theme),
  [SMT_FILE_PATH] SMT/HM_LE_3d.hafsmt, [VOICE_FILE_PATH] RG_ADPCM/
- Default pos [LONG] 127 1 47, [LAT] 37 29 42.
- `md_3d_SD.xml`: render resources on DiskA2 (fonts hcr_*.fcf, styles *.mst, EGL_DATA) + HAFMMA archives on SD.
- Map/app match: `MAP_APP_MATCH_INFO_KOR.inf` = "103" on SD and on DiskA – must be equal. `mapmodule.bin` = "KOR.09.52.54.102".

## HAF format
- Header: "FORMAT_VERSION_xx.yy.zz" @0, "DATA_VERSION_..." @64.
- Shared dataset ID `05 71 2b 78` in hafp@128, hafr@128, haft@64.
- Coordinates in 1/360000 deg (hafp default center 0x02B96125/0x00CE2784 = 126.95E/37.53N).
  hafr bbox records 28 bytes: u16, u16 0x77a5, u32, u32, i32 latMax, latMin, lonMin, lonMax.
- TPEG posinfo.txt uses 1/36000 deg.
- Reader in navi.exe: modules mi/mima/mimn (parcel/mesh index, levels), rd (draw), rp (route), rg (guidance).
- Entropy: hafp 5.2, hafr 5.45, haft 4.8 → not encrypted. HAFMMA 7.7–7.9 = image/voice containers.
- navi.exe has checksum checks ("checksum check error", "Invalid version") – location TBD (maybe backup files only).

## Extracted
- app/navi.exe (6.4 MB, MIPS), MNSearch_DLL.dll, TrafficSumDrawEngine.dll, AuxMath.dll, ModelDef.xml, MD_3d_SD.XML, Navi_sd.inf

## .hafp main map – DECODED (verified by rendering Korea, haf/render.py)
- Header block size = ((u32@0x23c >> 8) + 0x11e) * 2. Bbox @0x80: lonMin, latMin, lonMax, latMax (i32, 1/360000 deg).
  Center @0xa6. Flags byte @0x94 (0x40: extra 0x100 table after header; 0x80: polygon pools have k field).
- Version check: first 32 bytes "FORMAT_VERSION_03.05.05" parsed and compared to app's expected version.
- Admin index from 0x246: 14-byte recs [u32 admin_code][u16][u16 0x100][u32 first][u16 count]; then
  name table [u8 len][u8 1][utf16 name][u32].
- Parcel index @ u32@0x200*4, size u16@0x204*2. 7 levels; level rec @ L*0x14: bytes +0xe..+0x15 = 4 tiers (nx-1,ny-1),
  u16 @+0x1e = tier1 table (u16 units). Tier1 8B: [?][fileid&7][i32 tier2 off(u16 units)][u16]; tier2 6B @ off*2+i2*6:
  [i32 file off/4][u16 len/2] → tier3 table in file; tier3 entry @ i3*8+4: [i32 off/4][u24 size | comp<<24]
  (size 0 → indirect). Empty parcel = shared 4-byte stub.
- Tile key: tier index = y*nx + x; global gx = (x1*n2x+x2)*n3x+x3, y from south. Tile spans bbox/(n1*n2*n3).
- Parcel: [u32 uncompressed][zlib] if comp==1 else raw. Header u32[0] flags (0x6000 must be 0; optional blocks
  0x1000,0x800 +2; 0x400 +4; 0x200,0x100,0x8000 +6 after offset 0xc), byte[7] = road table off/2,
  u32[1]&0xffffff = background table off/2, u32[2] = another table off/2.
- Background table: [u8 n][u8] + n×10B [u16 cell=(col<<13|row<<10)][u32 off/2][u32 len/2] (5x5 cells, 2250x1500 each).
- Section: u32[0]>>23 = groups; group g: u32 @S+4+8g = off/2. Group: [u8 nblocks][u8] + 6B blocks
  [u8 n][u8 n_hi|type<<6][u32 pool off/2]. type 2 = polygon (clipped to cell), 1 = polyline.
- Pool: u16 npts, (type2: u16 k), pts (u16 x,u16 y) local 0..11250 x 0..7500, (type2: k*6B), then items
  [b0&0x1f = size/2][..][u16 first pt][u11 count]...

## .hafr routing (partial)
- Loader FUN_00480e94 (navi.exe). Header @0: FORMAT/DATA version strings; @0x80 dataset id 0x782b7105 (same as hafp);
  @0x84 flags (bit30 = per-region extra size array present); @0x88 u16 nlevels(4); @0x8a u16 total regions(186);
  @0x94 level table 4B each [0x65][lvl<<2 (byte>>2 = level)][u16 count] -> counts 1,8,20,157 (levels 3..0).
- Region records @0x94+4*nlev, 32B: [i32 N,S,W,E (1/360000 deg)][u16 parent][u16 idx][u16 nchild][u16 0x77a5][u32 off/4][u32 size_u16]
  then extra u32 per region (u16 units). Region block at off*4, length (size+extra)*2, raw (no zlib).
- Region block: u32 table of (offset_u16, count) pairs: [1]=node table off, [2]=node count, [3]=link table off,
  [11]/[12]/[13]..., [0xb]=+0x2c sorted range table (binary search, entries (hdr byte3+0x10) bytes), [0xd]=+0x34 misc hdr.
- Node record 6B at (T[1]+2+3n)*2: u16 flags (0x1f00 = number of links, 0x8000 wide, 0x10 +2, 0x8, 0x4), u16 link-table index, u16 (&7 ...).
- Accessors: FUN_00483660/4836c4/48389c/483abc/483be0/483d18/483edc/483f50/484c90/484d34.

## Egypt build (v1, display only)
- Data: Overture 2026-09-23.1 (OSM-derived) via anonymous S3 (Geofabrik/OSM hosts blocked). /root/egypt/*.parquet
- haf/egypt_build.py -> parcels_L*.pkl; haf/labels.py adds English labels + writes final HM_LE_3D.hafp.
- Grid kept identical to Korean (32 x 21.333 deg), bbox shifted: lon 16..48, lat 13.667..35; center Cairo.
- Class/style mapping: see CATS in egypt_build.py.
- Verified: all generated parcels round-trip through parser; rendered L4 (Egypt) and L5 (Cairo).
- v1 keeps all other Korean files (hafr, haft, hafh, hafrd, search) unchanged -> routing/search won't work in Egypt.

## .hafr region block – more (session 2)
- T = 16 x i32 at block start. Pairs: (T1 node_tbl_off_u16, T2 node_count), T3 adjacency base (u16), T11 link table off (+0x2c),
  T12 (+0x30) link count/flag, T13 (+0x34) misc header off, T14 (+0x38) count. T0 flags (bit31 + small value).
- Misc @T13: [u32 45000][u32 30000] = region-local extent (4x hafp tile units), [u8 4][u8 3][u16 0xa][u16 0x30][u16 0x3a][u16 n][..]
  then boundary points as (i32 lat, i32 lon) in 1/360000 deg (region 60 origin 34.833N 128.875E).
- Node table @T1*2: 4-byte header, then 6B nodes [u16 flags][u16 adj_off_u16][u16 x]; flags&0x1f00>>8 = n links,
  0x8000 = wide (8B link refs incl. region id), 0x10 = +2 bytes, 0x08 = adj offset *4 instead of *2.
- Adjacency @ (T3 + node.adj [*2 if flag8])*2 (+2 if 0x10): n_links x 6B (or 8B) refs, then per-link extra.
- Link table @T11*2: [u16 count][u8][u8 esz-0x10] then esz-byte records sorted by u32 key (+u16 range) –
  key looks like hafp road-link id (binary search FUN_00483f50) => hafr routing depends on hafp road-link tables (L6 extended sections).
- Needed next: Seoul L6 hafp slice (extended sections / road table) + rest of hafr (regions beyond 16MB).

## Session 3: data received
- send/HM_LE_3d.hafr = FULL hafr (46,344,328 B, all 186 regions).
- send/hafp_0_41M.bin = hafp bytes 0..41.9M (L0-L4 complete, L5 1136 parcels). send/hafp_sparse.bin = same + Seoul L6 slice
  at 936101784 (+24MB, 161 parcels of tile (1,226)).
- hafr nodes: node count n = node_hdr u16[0]; T2 = 3n+3; T3 = T2+34 (relative offsets).
- L5: 511/1136 parcels have extended sections (section u32 bit31; header +8B [u32 off][u32 len] after group table)
  ext struct: "00 04 00 0d 06 00 00 00 [u32][u32 4][u32][u16 n]" then 12B records [u32 link-id like 0xf32fdd2c][u16 0x3800/0x4000][u32 off][u16 idx][u16 cnt] ... then point data.
- L6 parcels: hdr 0x41f10/0x41f11/0x41d0d (blocks 0x200,0x100 present, hdr size 0x10/0x11 u16), byte[7] road table present.
  Road table: u16 hdr (bits 0x3c00>>10 = n groups; 0x8000 clear:+4, 0x4000 clear:+6, 0x100:+6, 0x200:+8), then n x 6B
  [i32 off_u16 | -1][u16 count(12 bits)]; records at tbl+off*2+2, next = cur + ((u32>>14)&0xffff)*2. Flags decoded by
  FUN_001753ec / FUN_00178354 (bits 31,26-28,23,22,21,20,19). Records contain u16 local point lists (road geometry).

## Session 3b
- haf/hafr.py reader. hafr block: 16 x i32 T, then sections chained (verified 186/186):
  S1 nodes (T1=34,T2), S2 adjacency (T3,T4), S3 (T5,T6), S4 (T7,T8), S5 (T9,T10), S6 links (T11,T12), S7 misc (T13,T14);
  last ends at main size; then 'extra' area (size from per-region extra array). Empty section = (-1,0).
- Nodes: [u16 n][u16 m] + n x 6B, size rounded to even u16 (3n+2 or 3n+3).
- Link refs in adjacency: [u16 target node][u16 link idx][u16 flags] (+ [u16 region] when node flag 0x8000 'wide').
- Links table: [u16 nl][u8][u8 esz-16] + nl x 24B, sorted by u32 key (+u16 range); 2 regions use 16B.
- Misc (S7): [45000][30000][nx][ny][3 offsets][count] + sub-grid corner points (lat,lon 1/360000).
- haf/roadtbl.py: L6 road table parser (verified chaining). Seoul tile (1,226,863): 6 groups: 0 empty, 1:465, 2:164, 3:14, 4:83, 5 empty.
  Record: [u32 flags(14b) | size_u16<<14 | 2 flag bits][u16][u16][u16][u32 id-like][...attrs...][u16 x,y points].
- hafr link keys (e.g. 74099..1048489 in region 162) did NOT appear directly as u32 in hafp parcel -> mapping still unknown.
- Road record head u32: bits0-5 hdr_len(u16 units), bits6-13 n_sub (sub-links), bits14-29 rec size (u16), bits30-31 flags.
  Sub-records: equal size = u16@(rec+hdr*2+4)/n_sub, sub k at rec + hdr*2 + k*subsz (FUN_00178188).
  Sub-record decoder FUN_00178884 -> 0x68 struct: [4B][2B][n pairs of (u32,u32) where n=((flags>>26)&7)+1 if flag31]
  then optional fields by flags 0x800000(2+2),0x400000(4|8),0x100000(2),0x80000(2),0x40000((b>>24&3)+1)*4, ...
  flags come from FUN_001753ec(record hdr, sub). Shape pointer (FUN_00178354): rec + ((u15@+4)*2 + u16@+6)*2.
- First render of shapes (haf/seoul_roads_hyp.png) partially road-like -> point-count/extent still wrong.

## Session 4: ROAD RECORD + hafp<->hafr LINK DECODED
- Road record (L6 road table): [u32 head][u16 A=npts][u16 B=shape off (u16 units)][u32@8 ?][u32@10 ROAD ID][..to hdr_len]
  then n_sub sub-records (equal size), then shape at rec+B*2: A x (u16 x,u16 y) tile-local + bbox [minx,miny,maxx,maxy].
  Verified 726/726 (bbox == min/max of points, shape ends at record end). Render: haf/seoul_roads_v2.png (real Seoul streets).
- u32@10 = road id. hafr link records [u32 key][u16 range] cover road ids key..key+range (consecutive chain).
  Groups 0,2,3,4,5 -> 100% inside hafr intervals; group 1 (local streets, ids > max hafr key 1,051,518) not routable.
  Group 2 -> hafr level 0; groups 3,4,5 also in levels 1,2 (hierarchy).
- Adjacency ref = [u16 target node][u16 link idx (into region link table)][u16 flags/cost bits] (+[u16 level-0 region idx] if node wide 0x8000).
  Verified: node 152 -> (153, link 3401) and node 153 -> (152, link 3401); nodes' links share road endpoints (168 nodes, rest = data outside slice / tile-split roads).
- Link record 24B: [u32 first road id][u16 range][u16 class/flags e.g. 0x40b0][u16 0x0a00][u16 ?][u16 ?][u16 ?][u16 0xffff][u16 0/1]...
  length not directly in u16@6..14 (corr < .4) -> cost in bitfields/other table (TODO).
- NODE COORDS (verified, median err 1.8 m): misc S7 = [u32 ex=45000][u32 ey=30000][u8 nx][u8 ny][u16 o1 corners][u16 o2][u16 o3 nodes][u16 cnt=2n][u8 4]
  ex,ey = region size in 1/360000 deg (0.125 x 0.0833 for level-0 region 162). Node u32 @ misc+o3*2+4i:
  x=(v>>12)&0xfff, y=v&0xfff  (scaled 4096 over ex/ey from region SW corner), bits 24+ = cell (0 seen).
- Adjacency block per node (98% exact): [2B if f&0x10][nl x 6|8][ (cc>>8) x u16 turn codes ][u16 if cc&7][u16 if f&4][u8 k][u8 n][k x u16][n x u32]
  (rare: flag 0x20 shared blocks, flag 8 = adj offset*2 -> avoid when generating).
- Extra area after main: table of (u32 off_u16,u32 size_u16) pairs chained; sec0 = per-link shape index for route line
  (FUN_00484550: entry width byte@0x12 (2 or 4); 0xffff = straight between nodes) ; sec1/sec2 = optional sorted 6B lookup tables
  (count @+0x10 15 bits, entries @+0x14; count 0 => feature absent).
- FULL GRAPH DECODED & RENDERED (haf/korea_hafr_L0.png 1,064,299 edges; L1 129,546; L2 54,297):
  misc nx x ny = grid of corner points (lat,lon i32) listed row-major (lat rows); node cell = v>>24 indexes corner list;
  node pos = corner + (x/4096*ex, y/4096*ey) in 1/360000 deg. Region 29 (w=8, nx=ny=0): node entries are 8B (i32 lat?, i32 lon).
  hafr.py: node_coords(), node_refs().

## Session 5: semantics for generation
- Node table hdr: [u16 n][u16 m = total link refs].
- Node flags: 0x6000 junction (nl>=3 mostly), 0x4000 through/dead-end (nl 1-2); 0x8000 border(wide); 0x80 turn table; 0x40, 0x20 rare.
- Turn codes (cc>>8 count): u-turn entries per link (i<<11)|(i<<6)|0x3f e.g. 0x3f,0x87f,0x10bf,0x18ff; dead-end nl=1: 0xf81f,0x7df.
  then [u8 k=0][u8 n=0] for normal nodes.
- Adjacency flags u16: bits0-7 heading (256 = 360deg, corr .845 with straight bearing), bits 8-10 small attr (0-3),
  bit13 = direction along link, bits14-15 access: two-way ends (6,7); one-way pairs (4,3) or (2,5) in hi3 = flags>>13.
- Link record 24B: [u32 first road id][u16 range][u16@6 class bits (0x90/0x80/0xb0 + hi 0x20/0x40/0x50)][u16@8 bits11-15 level code
  (L1=3, L2=4; L0 varies 1/2/4)][u16@10 type/speed bits][u16@12 LENGTH METERS][u16@14 ?][u16@16 0xffff][u16@18 small][u32@20 0].
  Typical per (level, road group) tuples printed in session (e.g. L0 group2: 0x80/0x800/0xc860; group4: 0x2090/0x800/0x8514; group5: 0x40b0/0x1000/0x8544).
- Road groups: 1 local (non-routable, ids > hafr max), 2 collectors, 3 national?, 4 major (orange), 5 highways, 0 ferry?.
- Road record header: hdr_len 16 or 18 B; bytes 8-9 group-specific code (g1 0x9e00/0xae00/0x9e40, g2 0x8e80/0x8ec0, g4 0x5e80, g5 0x18d0..)
  sub-records (18/22/26/30 B): [u8][u8 class 0x10/0x20/0x40][0x10][flags 0/0x40/0x80][u16 size][u16 from_node][u16 to_node]...
  from/to are tile-local node ids (consecutive) -> hafp tile has its own node numbering (TODO: where node table lives: hdr blocks 0x200/0x100?).

## Session 6: device boot loop with v1 ("Preparing Navigation" -> reboot)
- v1 tiles far exceeded Korean complexity: max pts/pool L2 24805 vs KOR 2722; L5 bytes 1.88MB vs 413KB.
- Korean max per level (n, maxbytes, pts/cell, pts/pool, items/pool): L0 (4,184556,8512,6199,88) L2 (17,255448,4159,2722,579)
  L3 (49,215204,2402,1038,224) L4 (574,65000,602,382,61) L5 (2150,412716,1197,795,173) L6-Seoul (4923 pts/cell, 2599 pts/pool, 401 items/pool).
- v1.1: egypt_build.too_big(): BUDGET bytes + MAX_POOL_PTS 2400, MAX_POOL_ITEMS 400, MAX_CELL_PTS 4000, degrade deg 1..8.
- Parcel headers verified same as Korean background-only type (0x41c0a, byte7=0xff no road table) -> also exists in KOR L6.
- Diagnostic files: test_C_empty.hafp (header+index, all stubs, 110KB), test_D_L0-3.hafp (only L0-L3, 5.1MB).
- v1.1 built: polygon parts exploded + tiny parts/holes dropped (amin*4^deg), labels capped per level CAP={0:3,1:20,2:30,3:70,4:60,5:200,6:400}
  sorted by class then population. Max bytes per level now L2 104K, L3 186K, L4 63.6K, L5 296K, L6 188K (all <= Korean max).
  /root/egypt/HM_LE_3D_v11.hafp 312,439,140 B MD5 ca40978c8ccd6f5fcbc069ca53f0678d; zip MD5 1584ef5898b9f153d4896a0e601dd20e (5 parts in parts11/).
- v1.1 ALSO boot-loops on device (user report). Size is NOT (only) the cause.
- Navi_sd.inf: [WATCH_DOG_TIMER] 6000, [DEBUG_WATCH_DOG] 1 -> NaviAliveChecker.exe reboots if UI thread blocks >6s.
  CNaviWidget::Draw first MD draw retries up to 10x Sleep(1000) when draw result (FUN_00131100 -> FUN_0017d134 imdDrawMap) not 0/1 -> blocks >6s.
- Header/index diff vs Korean: ONLY bbox @0x80..0x8f and center @0xa6..0xad differ; level records + rest of header byte-identical.
- MAP.hdr covers only DiskA2 files (no SD map files) -> no checksum on hafp there.
- Diagnostic pack tests2/Egypt_Tests2.zip (MD5 179fef01...): 1_C_empty, 2_K_korean_tiles (real Korean parcels w/o road table cycled into Egypt slots),
  3_E_noL6 (v1.1 L0-L5), 4_D_L0-3. Awaiting device results.

## Session 7: header bisection on the ORIGINAL Korean hafp (tests/make_test_Z.py)
- Egypt_Tests2 (C_empty, K_korean_tiles, E_noL6, D_L0-3): ALL reboot -> parcel content is not the cause.
- Z0 untouched copy on the spare card = OK; Z1 bbox+center -> Egypt = REBOOT;
  Z4 lonMax +1 unit = OK (no header checksum); Z2 center -> Cairo only = OK; Z3 bbox -> Egypt only = REBOOT.
- Z5 bbox shifted +32 deg lon (140..172E, car in Egypt still outside) = REBOOT (ran longer than usual before reboot).
  => not "car GPS inside the map". Any large move of the bbox origin breaks start-up.
- Leading hypothesis: start-up position (Navi_sd.inf default 127 1 47 E / 37 29 42 N = Seoul, or saved last position)
  must be inside the hafp bbox; otherwise the first MD draw fails, CNaviWidget::Draw retries 10x1s, watchdog (6 s) reboots.
  Alternative: other files (hafr/haft/hafh/hafrd/Admin) hold absolute Korean coordinates that must lie inside the bbox.
- Next: Z6 shift +1 deg (Seoul inside) and Z7 shift +19.2 deg (Seoul just outside, lonMin 127.2).
  Z6 OK + Z7 REBOOT => start position; both REBOOT => consistency with other files.
- Z6 (+1 deg, Seoul inside) = OK, boots and shows the map ("info incomplete" - expected: drawn map is offset 1 deg
  from hafr/search/GPS). Large origin shift alone does NOT break start-up. Z7 pending.
- Z7 (+19.2 deg, Seoul just outside, lonMin 127.2) = REBOOT.
  => CONFIRMED: start-up position (Seoul: Navi_sd.inf default or saved last position) must lie inside the hafp bbox.
     Egypt map content is fine; it reboots only because the unit starts at Seoul.
- Next: Z8 "bridge" = Korean hafp with bbox stretched to lon 16..140, lat 13.667..49 (contains Seoul AND Egypt).
  If it boots and the unit takes a GPS fix in Egypt and saves it as last position, then Z3 / Egypt v1.1 should boot.
  If the start position is always the Navi_sd.inf default, the Egypt map bbox itself must contain Seoul.
- Z8 bridge (bbox lon 16..140, lat 13.667..49) = BOOTS. Map blank (stretched Korean content, expected).
  Korean favourites shown ~8400 km away => unit accepted the Egypt GPS fix as current position (inside bbox).
  Next: Egypt v1.1 (HM_LE_3D_v11.hafp, 312,439,140 B) after a proper shutdown on Z8, to check the saved start position.
- Egypt v1.1 after Z8 run = REBOOT. Either the start position was not saved from Z8 (always Navi_sd.inf default Seoul?)
  or v1.1 content has a second problem. Next: Z3 (Egypt bbox, Korean content) - OK => position saved, v1.1 content bad;
  REBOOT => start position not saved -> plan B: grow the v1.1 top-tier grid (x4 lon, x2 lat from same SW origin:
  lon 16..144, lat 13.667..56.333) so Seoul lies inside, Egypt parcels keep their tile keys, new cells empty.
- Z3 after a proper Z8 run/shutdown = REBOOT => start position is NOT taken from the Z8 session; unit always starts at Seoul.
- Plan B tool: tests/make_egypt_wide.py - copies Egypt v1.1, multiplies every level's top-tier grid x4 (lon) x2 (lat)
  from the same SW corner (tile size unchanged), new tier-1 tables appended in a new index at end of file,
  bbox -> lon 16..144, lat 13.667..56.333 (Seoul inside). Self-checks; tested on a synthetic hafp only.
- *** HM_LE_3D_W (v1.1 widened to lon 16..144, lat 13.667..56.333) BOOTS on the device. ***
  First Egypt map that opens. Only place-name labels visible, only at the ~6.4 km zoom step; nothing at other zooms,
  no area/line drawing reported. Next: photos per zoom step to map scale -> level, check label positions vs GPS.
- Widened 33HM_LE_3D.hafp (48.6 MB) - photos show EGYPTIAN labels at 400 m, 800 m, 1.6 km, 3.2 km, 6.4 km, correct
  places (Cairo, Alexandria); still NO areas/lines at any zoom. So 48.6 MB = 3_E_noL6 (v1.1 L0-L5), not 2_K;
  2_K must be 11HM_LE_3D.hafp (228 MB). Full v1.1 (with L6) showed labels only at 6.4 km => L6 parcels draw nothing
  (near zooms use L6); without L6 the unit falls back to L5 and its labels show. Shapes fail on every level.
  Next: widened 2_K (Korean shapes in Egypt slots) to split "our shape encoding" vs "grid/widening".
- Widened 2_K (11HM_LE_3D.hafp, real Korean parcels in Egypt slots) = boots, NOTHING drawn at 400 m / 6.4 km,
  but the top bar shows a Korean address ("Incheon Seo-gu Geomdan 5-dong") at an Egypt cursor => the parcel IS read.
  Real Korean shapes are not drawn either => not our shape encoding. Z8 (only bbox enlarged) also drew nothing,
  Z6 (bbox shifted, same size) drew. => shapes need bbox SIZE 32 x 21.333 deg (tile size taken from bbox and some
  grid count we did not change, e.g. in the header). Next: tests/hdrdump.py on Korean original vs W.
- hdrdump (Korean / Egypt v1.1 / W): header identical except bbox, center, index ptr/size. Index level records
  (14 B from I+0xc+L*0x14): [u8 a][u8 (L+1)<<3|7][4 tiers (nx-1,ny-1)][u16 11250][u16 7500][u16 11250][u16 7500][u16 tbl].
  I[0] u16 == header u16@0x204 (index size, u16 units) - make_egypt_wide.py left it at 0x106a while header says 0x126a
  -> the new top-tier tables lie past the size the index claims. Fixed in make_egypt_wide.py; test W2 = W with I[0]=0x126a.
- W2 = W with I[0] = 0x126a: "Navi.exe application error, system must shut down" (Korean dialog) at Preparing
  Navigation and while browsing (Cairo 6.4 km and Seoul 200-400 m). => I[0] is read and matters; with the old value
  (0x106a = start of the appended L0 table in W) the unit runs but shapes are not drawn. Need navi.exe to see how
  I[0] and the tier tables are used (tests/get_navi_exe.py extracts it from the update package). Card back to W.
- navi.exe (md5 732d5e417c55b0d790afdfeb9e27296d) decompiled again (Ghidra 11.1.2 headless). hafp loader FUN_0016a030:
  reads header, index (size = header u16@0x204*2), level recs at I+L*0x14 (+0xd level code, +0xe..+0x15 four tiers,
  +0x16..+0x1c extents), I+8 = level count; tile size = (bbox*10)/(n1*n2*n3) (FUN_0016c2bc, FUN_00179348);
  tier lookup FUN_0016b6a8; empty tier-1 entry -> u16@+6 + 1. I[0] is NOT read through the index pointer in these
  functions; the widening is consistent with every grid computation found so far. Bounds check for positions:
  FUN_0016c6xx/233030 (lonMin <= x <= lonMax ...). Start position: Navi_sd.inf [LONG]/[LAT] on DiskA (not on SD).
  Open question: do ANY bbox-modified files draw shapes (Z4/Z6 were only judged "boots")?
- Z6 video (Korean map, bbox shifted +1 deg, same size): FULL drawing - blue sea, land, green areas, roads, labels
  (Incheon/Ganghwa islands). => moving the bbox is fine; the top-tier WIDENING is what stops all area/line drawing
  (W, KW, E_noL6-wide: labels only, even sea fill missing).
- Z6 second video: whole Korea drawn (roads, land, sea) at 6.4 km .. 50 km.
- Hypothesis: the drawing path limits/validates the TOP tier (all Korean levels have n1 <= 2x2; W uses 4x2 / 8x4;
  W kept I[0] = old size -> labels only; W2 with I[0] = new size -> crash). New tool tests/make_egypt_wide2.py keeps
  the top tier and multiplies tier 2 (x4 lon, x2 lat), all tiles move into top cell (0,0), tier-1 tables rewritten
  in place, new tier-2 tables appended, I[0] and header size updated. Tested on a synthetic file with the real dims
  (772 tiles, 0 mismatches). Next device test: V = v1.1 through make_egypt_wide2.py.
- V (v1.1 through make_egypt_wide2.py, tier 2 x4/x2, top tier kept) = BOOTS, same as W: Egyptian labels at the
  right places (Qalyub, Imbaba, Kardasa, 6th October blocks), NO areas/lines/sea at any zoom; Korea area = empty.
  => growing tier 1 or tier 2 makes no difference. Common factor of every no-shape file (Z8, W, KW, V):
  bbox SIZE differs from the original 32 x 21.333 deg; Z6 (same size, shifted) draws.
- Next: control tests on the KOREAN original with make_egypt_wide2.py (now takes optional WX WY; tests/KV.bat):
  KV = x4/x2 (same widening as V), K2 = x2/x1. Korea draws in KV => widening OK, Egypt content is the problem;
  K2 draws, KV not => a size limit; neither draws => any bbox-size change breaks shapes -> navi.exe draw path.
- *** KV (Korean original through make_egypt_wide2.py 4 2, bbox lon 108..236, lat 27.667..70.333) = FULL DRAWING ***
  (Korea roads/land/sea, Japan). => the wide2 widening is valid. But panning stops ~1700 km W / ~1000 km E of Seoul
  = the ORIGINAL bounds 108..140: some other file holds the bounds used for panning (and probably for shape drawing).
  Egypt (lon 25..35) lies outside those Korean bounds -> likely why V draws labels but no shapes.
  K2 (2 1) impossible: top tier 2x2 at L4-6 must fit the multiplier (use 2 2 if needed).
- Next: tests/find_bbox.py scans every SD file for the Korean bounds values to find that file.
- find_bbox.py on D:\K3\SDHC (hafp scanned fully, other files first 16 MB): the exact Korean bounds (i32 1/360000 deg)
  exist ONLY in the hafp header @0x80. The pan clamp 108..140 comes from somewhere else (DiskA2/navi resources,
  a derived value, or another encoding, e.g. union of hafr region bboxes). Parked; next decisive test is
  KE = 2_K (11HM_LE_3D.hafp, Korean parcels in Egypt slots) through make_egypt_wide2.py.
- KE (2_K = real Korean parcels in Egypt slots, through make_egypt_wide2.py) = boots, NOTHING drawn in Egypt
  (Korean LABELS shown in Egypt: Goheung County Office, Goheungbando Island, Duwon-myeon; NO shapes), Korean favourite 8461 km away = empty (expected). KV (same widening, Korean content at
  Korean position) draws everything. => content is not the problem; drawing fails at the Egypt POSITION.
  Matches the pan clamp seen in KV (108..140): some hidden bounds (not in any SD file as i32 1/360000 deg) limit
  drawing/panning to the original Korean area. Next: find their source in navi.exe (or DiskA2 resources).
- navi.exe (same md5) decompiled again in-session. hafp header bbox -> DAT_006d0320..32c (x10 -> 0340..034c,
  width/height 0350/0354); only 5 functions use them (loader, tile lookup FUN_001739c4, tile size). No hard-coded
  108/140/27.667/49 in any unit except FUN_0030d634 defaults (TPEG/traffic module, lon 108..140 lat 27..49 in 1e-5 deg,
  overridable) - probably not the draw clip.
- find_bbox.py now also checks 1/3600000, 1e-5, 1e-6 deg and float/double.
- Next: Z9 = Korean original shifted +12 deg (lon 120..152, Seoul inside): Korea drawn at ~136..144 across lon 140.
  Shapes cut at 140 => fixed clip at the old Korean edge; all drawn => clip moves with the bbox (then why not in KE?).
- Report relayed via the old session (test not named, most likely Z9 - the only test pending; V was already
  recorded above with videos): map shows black and blue fills and saved-place dots, no clear features.
  Fits Z9 (Korean land/sea drawn 12 deg east of the real place). Photos/video and pan limits still needed.
  Afterwards the SD card was briefly not readable on the laptop; it works again (no format, nothing lost).
- *** Z9 (Korean original, bbox +12 deg: lon 120..152) video: sea/land drawn, then a STRAIGHT VERTICAL CUT through
  the sea ~870 km east of the cursor start; beyond it only plain background. Panning continues to ~1752 km east
  (bbox edge 152). => shapes are clipped at a FIXED meridian near the old Korean lonMax (~140), independent of
  the hafp bbox; labels are not clipped. Explains V/KE (Egypt outside the fixed window).
  The only 108/140/27/49 constants in navi.exe: FUN_0030d634 (SDI/TPEG module) window lon 108..140 lat 27..49
  (1e-5 deg), set from parameters with these defaults - check whether the map drawer reads it.
  Next: get every .xml/.dll/.inf from APP.spd (get_navi_exe.py ... all) - md_3d_SD.xml / draw DLLs may hold the window.
- APP.spd fully extracted (110 files: exe/dll/xml/inf). find_bbox over all of them: the only Korean-bounds hit is
  navi.exe FUN_0030d634 (TPEG window). md_3d_sd.xml only lists DiskA2 resources (map_3d.iaf, app_3d.iaf, fonts,
  an100_3d_0x.mst styles, hm_city.mst, EGL_DATA). Next: extract the DiskA2 render resources (mst/iaf) from MAP.spd
  and scan them (get_navi_exe.py ... ext:mst,iaf).
- previews/arabic_unit_2026-12-29/: 7 user photos of an Arabic-firmware head unit (kept for later, per user).
- res_out (an100_3d_01..04.mst from MAP.spd): no Korean bounds. iaf names not found in MAP.hdr.
- *** ROOT CAUSE FOUND in navi.exe: the GL map renderer (FUN_001c1cc8, FUN_001c207c, FUN_001c3ea0, FUN_001c5444,
  FUN_001c8a48, setup in FUN_001cd664) uses a HARD-CODED render grid in 1/3600000 deg:
  origin lon 0x172c9e00 = 108.0 E, lat 99600000 = 27.667 N (also 0x172c9e64 / 0x5efc6e4 = origin + 100 units),
  window DAT_006d5e00=108, DAT_006d1e60=27.667, DAT_006d6c08=504000000=140.0, DAT_006d1f64=0xa83a680=49.0,
  grid size 0x6ddd000 = 115200000 = 32 deg and 76800000 = 21.333 deg (DAT_006d83e8 / DAT_006d62a0 = cells).
  Render tiles are addressed from that fixed origin and looked up with FUN_0016c8ac (hafp tile lookup), so shapes
  are drawn only inside lon 108..140, lat 27.667..49 whatever the hafp header says. Labels use another path.
  This explains V, W, KE (labels only) and the Z9 cut at lon 140.
- Consequence: no hafp-only fix can draw Egypt. Fix = patch these immediates in navi.exe (e.g. origin 16.0 E /
  13.667 N, same 32 x 21.333 size = exactly the Egypt v1.1 bbox, no widening needed) and, in the same APP package,
  Navi_sd.inf [LONG]/[LAT] -> Cairo. Needs a safe way to install a modified APP.spd (install.exe formats DiskA;
  check APP.hdr checksums first). HIGH RISK of bricking - do not try without a verified recovery path.

## Session 8: safe-patch study (update package checks)
- install.md5 = MD5(install.exe) (verified). install.crc = text: line 1 = CRC32 of the rest; then per file
  "name<TAB>size<TAB>crc32 per 32 MiB chunk..." (hdr lines verified; chunk size 32 MiB inferred from chunk counts).
- *.hdr: "HACO STDAVN UPGRADE IMAGE", u32@0x20 = 20090316 (version), u32@0x24 = hdr size, 0x28..0x37 = MD5 of
  hdr[0x38:] (verified for all 6 hdr; install.exe FUN_000164ec checks magic, version, size, this MD5).
- APP.hdr file entry: [u32 usize][01 00 00 nlen][name utf16, nlen chars incl. NUL padding][MD5 16][u32 0]
  [u32 offset in APP.spd.000][u32 usize][u32 csize]; dir entries type 0; one type-2 entry (gen30_av.rsc, 32 MiB,
  different layout). Streams are contiguous in offset order (one gap = the type-2 file); last ends at spd size
  (u32@0x118). Field @0x110 unknown. navi.exe @71,515,310 csize 2,255,713; Navi_sd.inf next @73,771,023 csize 1,539.
- navi.exe patch sites (lui/ori pairs, file has 27): lon 108.0 x13, lat 27.667 x12, lon 140 (0x1cdd40/4c),
  lat 49 (0x1cdd44/50), w 32 deg (0x1cdc50/5c), h 21.333 (0x1cdc9c/a0) - see scratch scan_imm.py logic.
  Egypt v1.1 bbox in 1/3600000 deg: lon 57,600,000..172,800,000, lat 49,200,000..126,000,000 (same 32 x 21.333).
- tests/pkg_verify.py: read-only check of every package checksum (run on the PC against D:\K3\SDHC).
- pkg_verify.py on the real D:\K3\SDHC: 0 problems - all install.crc chunk CRCs (32 MiB), all hdr MD5s and all
  565 APP files (zlib -> size + MD5) match. Field @0x110 (+0x114 hi) = total bytes for the progress bar only
  (install.exe divides written*100 by it) - unchanged when navi.exe keeps its size. Original navi.exe stream is
  not Python-zlib reproducible (irrelevant: any valid zlib stream is accepted).
- install.ini: per-module install/format flags ([app] install=1 format=1, [map] format=1, [bsp] ...).
- Update is started by modemanager.exe (DiskA app, not navi) / micom packet 0x33 "target sdcard"; it looks for
  install.exe + install.md5 on SD_CARD / USB / DiskB. Recovery copies: \DiskA5\install\install.a, AVNRecovery.exe
  ("/emergency", micom factory mode). A crash of navi.exe alone should not block the update path.
- tests/pkg_patch.py: builds a copy of the package with navi.exe's render grid moved to lon 16..48, lat 13.667..35
  (25 lui/ori pairs, each checked first; refuses any other navi.exe), recompresses navi.exe, shifts later
  offsets, fixes APP.hdr MD5, spd size and install.crc, then re-verifies everything. "nochange" mode rebuilds
  byte-identically. Tested on a synthetic package (real APP.hdr layout + real navi.exe): nochange identical,
  patched package passes pkg_verify (0 problems), 75 bytes of navi.exe changed.
- Safe order: (1) run the ORIGINAL update once (rollback rehearsal), (2) nochange rebuild must be byte-identical
  on the PC, (3) patched package + map card V (contains Seoul, so start-up works), (4) if anything is wrong,
  re-run the original package.
- !!! Head unit versions (System Update screen, photo 2026-12-30): S/W YD.KOR.SOP.14.052, FIRMWARE (micom)
  YD.KOR.00.169.170531, NAVI APP YD.KOR.00.17052314. The package in D:\K3\SDHC is OLDER: S/W 14.048 (2016-12-23),
  micom YD.KOR.00.155.161128. => do NOT run that package (downgrade incl. micom firmware). The navi.exe we
  analysed (md5 732d5e41...) is NOT the one running in the car; pkg_patch.py sites are for the old build only.
  The render-window code very likely exists in the newer build too, but the patch must be rebuilt from the
  car's version: need the official 14.052 (or newer) K3 YD package. MAP VER shows empty (modified hafp on card).
- CORRECTION: there are TWO cars. The 14.052 screen is a K3 2013 that uses the user's card. The user's own
  K3 2015 shows S/W YD.KOR.SOP.14.048, FIRMWARE YD.KOR.00.155.161128, NAVI APP YD.KOR.00.16121409,
  MAP KOR.09.52.54.102 = exactly the package in D:\K3\SDHC (module.ini micom 155.161128, mapmodule.bin
  KOR.09.52.54.102). => the analysed navi.exe / pkg_patch.py match the 2015 car; that package is also its
  rollback. Never install it on the 2013 car (14.052, newer micom 170531).
- All map tests so far (Z*, W, V, KV, KE, Z9) ran on the 2013 car (S/W 14.052, newer navi.exe). The render
  window code was found in the 2015 build (14.048), so both builds share it. Kia's updater refuses to work
  outside Korea, so no 14.052 package is available; the patch work targets the 2015 car (14.048) only.
- Recovery research: AVNRecovery.exe (decompiled): puts the micom in factory mode (MIM1:, cmd e0 01 64), then
  looks for install.exe at /SD_CARD/, /DiskB/, /DiskB2/ (root), copies it to \temp\install.exe and runs it
  (= full reinstall from the SD root package). Its launcher/trigger (BSP side) is not known yet.
  Official Kia path: Setup > System Update > Update with the update SD (update.kia.com guide); Hyundai TSB for
  Gen3 AVN reboot logic says the update SD starts the update automatically or via System Update.
  Unverified forum tip (2013-era Hyundai): hold RADIO+PHONE+SETUP ~20 s for factory update mode.
  Practical safety for the patch test: the patched build keeps Navi_sd.inf (start Seoul), so a reboot loop can be
  broken the way Z3/Z7 were (swap the card back to a map containing Seoul), then run the original 14.048 package.
- YouTube playlist PLpCj2ZVjaL32UE4aOLA26V-WH-TyDy2ln "تعريب شاشات كيا K3 2013-2018" (channel EgyMods, 11 videos,
  2023-2024): all are 14-19 s promo clips with background music; descriptions = only a WhatsApp number and the
  unit name (stock Kia K3 Korean AVN, iNavi RS/R100, iNavi NS/RS, Finedrive BF300, Android iNavi). Auto-captions
  of the 4 reachable videos are song lyrics - no technical content. 7 videos blocked by YouTube's bot check
  from this cloud IP; video frames not reachable (googlevideo hosts not allowed).
  Take-away: someone in Egypt sells "Arabic + Egypt maps" for the stock Korean K3 unit - most likely by
  cross-flashing a Middle-East (GCC) Gen3 AVN firmware + ME map (cf. the Arabic-firmware unit photos in
  previews/arabic_unit_2026-12-29). Alternative path to evaluate: obtain the ME firmware package for this unit.
- pkg_patch.py on the real package (PC): nochange rebuild byte-identical (APP.hdr md5 32a8d69f... = original,
  APP.spd.000 md5 83127f71...). Patched D:\K3\SDHC_EGY: navi.exe md5 1cad118c..., stream 2,255,713 -> 2,016,283,
  APP.hdr md5 02efd532430b821f81357670de792b52, APP.spd.000 md5 fda702891e3e3e4f69b89d28cb460735, self-check OK.
- pkg_verify on D:\K3\SDHC_EGY: 0 problems (APP.spd.000 93,577,618 B). Test plan: docs/PATCH_TEST_PLAN_AR.md.
- Card I:\ (2026-12-30): pkg_verify quick = 0 problems; root package is the original 14.048 (APP.spd.000 93,817,048, CRC32 520f8e14 = D:\K3\SDHC). Map on card = V.
