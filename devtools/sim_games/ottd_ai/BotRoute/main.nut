/* BotRoute: picks two towns, builds two drive-through bus stops, a depot and up to
   max_buses buses, then only logs BOTSTAT lines once a month. Dev-only (G09). */
class BotRoute extends AIController { constructor() {} }

/* Minimal binary heap for A*: items are [priority, tile]. */
class Heap {
  data = null;
  constructor() { data = []; }
  function len() { return data.len(); }
  function push(p, t) {
    data.append([p, t]); local i = data.len() - 1;
    while (i > 0) { local j = (i - 1) / 2; if (data[j][0] <= data[i][0]) break;
      local x = data[i]; data[i] = data[j]; data[j] = x; i = j; }
  }
  function pop() {
    local top = data[0]; local last = data.pop();
    if (data.len() > 0) { data[0] = last; local i = 0; local n = data.len();
      while (true) { local l = 2 * i + 1, r = l + 1, m = i;
        if (l < n && data[l][0] < data[m][0]) m = l;
        if (r < n && data[r][0] < data[m][0]) m = r;
        if (m == i) break; local x = data[i]; data[i] = data[m]; data[m] = x; i = m; } }
    return top[1];
  }
}

/* A* over tiles: existing road costs 1, new road 4; water, houses and steep slopes blocked. */
function BotRoute::FindPath(from, to, blocked) {
  local open = Heap(); local came = {}; local g = {};
  g[from] <- 0; open.push(AIMap.DistanceManhattan(from, to), from);
  local dirs = [AIMap.GetTileIndex(1, 0), AIMap.GetTileIndex(-1, 0), AIMap.GetTileIndex(0, 1), AIMap.GetTileIndex(0, -1)];
  local expanded = 0;
  while (open.len() > 0 && expanded < 40000) {
    local cur = open.pop(); expanded++;
    if (cur == to) { local path = [cur]; while (cur in came) { cur = came[cur]; path.append(cur); } path.reverse(); return path; }
    foreach (d in dirs) {
      local n = cur + d;
      if (!AIMap.IsValidTile(n) || (n in blocked)) continue;
      local road = AIRoad.IsRoadTile(n) && !AIRoad.IsDriveThroughRoadStationTile(n) && !AIRoad.IsRoadDepotTile(n);
      if (!road && n != to) {
        if (!AITile.IsBuildable(n) || AITile.IsWaterTile(n) || AITile.IsSteepSlope(AITile.GetSlope(n))) continue;
      }
      local cost = g[cur] + (road ? 1 : 4);
      if (!(n in g) || cost < g[n]) { g[n] <- cost; came[n] <- cur; open.push(cost + AIMap.DistanceManhattan(n, to), n); }
    }
  }
  return null;
}

/* Build road along A*; when a piece fails, block that tile and plan again (6 tries). */
function BotRoute::ConnectTowns(a, b) {
  local from = AITown.GetLocation(a), to = AITown.GetLocation(b); local blocked = {};
  for (local attempt = 0; attempt < 6; attempt++) {
    local path = this.FindPath(from, to, blocked);
    if (path == null) { this.Log("road no_path attempt=" + attempt); return false; }
    local ok = true;
    for (local i = 0; i + 1 < path.len(); i++) {
      local x = path[i], y = path[i + 1];
      if (AIRoad.AreRoadTilesConnected(x, y)) continue;
      if (!AIRoad.BuildRoad(x, y)) {
        if (AIError.GetLastError() == AIError.ERR_ALREADY_BUILT) continue;
        blocked[y] <- true; ok = false; break;
      }
    }
    if (ok) { this.Log("road built tiles=" + path.len() + " attempt=" + attempt); return true; }
  }
  this.Log("road failed"); return false;
}

function BotRoute::Log(msg) { AILog.Info("BOTSTAT " + msg); }

function BotRoute::PickPair(mode) {
  local towns = []; foreach (t, _ in AITownList()) towns.append(t);
  local best = null; local bestScore = -1; local pairs = [];
  foreach (a in towns) foreach (b in towns) {
    if (a >= b) continue;
    local d = AITile.GetDistanceManhattanToTile(AITown.GetLocation(a), AITown.GetLocation(b));
    if (d < 20 || d > 70) continue;
    pairs.append([a, b, d]);
    local s = min(AITown.GetPopulation(a), AITown.GetPopulation(b)) * 1000 - d;
    if (s > bestScore) { bestScore = s; best = [a, b, d]; }
  }
  if (pairs.len() == 0) return null;
  if (mode == 2) return pairs[AIBase.RandRange(pairs.len())];
  return best;
}

function BotRoute::BuildStop(town) {
  local c = AITown.GetLocation(town);
  local tiles = AITileList(); tiles.AddRectangle(c - AIMap.GetTileIndex(7, 7), c + AIMap.GetTileIndex(7, 7));
  tiles.Valuate(AIRoad.IsRoadTile); tiles.KeepValue(1);
  tiles.Valuate(AITile.GetDistanceManhattanToTile, c); tiles.Sort(AIList.SORT_BY_VALUE, true);
  local dx = AIMap.GetTileIndex(1, 0), dy = AIMap.GetTileIndex(0, 1);
  foreach (t, _ in tiles) {
    foreach (d in [dx, dy]) {
      if (!AIRoad.IsRoadTile(t - d) || !AIRoad.IsRoadTile(t + d)) continue;
      if (!AIRoad.AreRoadTilesConnected(t, t + d) || !AIRoad.AreRoadTilesConnected(t, t - d)) continue;
      if (AIRoad.GetNeighbourRoadCount(t) != 2) continue;
      if (AIRoad.BuildDriveThroughRoadStation(t, t + d, AIRoad.ROADVEHTYPE_BUS, AIStation.STATION_NEW)) return t;
    }
  }
  return null;
}

function BotRoute::BuildDepot(near) {
  local tiles = AITileList(); tiles.AddRectangle(near - AIMap.GetTileIndex(8, 8), near + AIMap.GetTileIndex(8, 8));
  tiles.Valuate(AITile.IsBuildable); tiles.KeepValue(1);
  tiles.Valuate(AITile.GetDistanceManhattanToTile, near); tiles.Sort(AIList.SORT_BY_VALUE, true);
  foreach (t, _ in tiles) {
    foreach (d in [AIMap.GetTileIndex(1, 0), AIMap.GetTileIndex(-1, 0), AIMap.GetTileIndex(0, 1), AIMap.GetTileIndex(0, -1)]) {
      local n = t + d;
      if (!AIRoad.IsRoadTile(n) || AIRoad.IsDriveThroughRoadStationTile(n)) continue;
      if (!AIRoad.BuildRoadDepot(t, n)) continue;
      if (AIRoad.BuildRoad(t, n)) return t;
      AITile.DemolishTile(t);
    }
  }
  return null;
}

function BotRoute::PickEngine() {
  local pax = null;
  foreach (c, _ in AICargoList()) if (AICargo.HasCargoClass(c, AICargo.CC_PASSENGERS)) { pax = c; break; }
  local list = AIEngineList(AIVehicle.VT_ROAD);
  list.Valuate(AIEngine.IsBuildable); list.KeepValue(1);
  list.Valuate(AIEngine.GetRoadType); list.KeepValue(AIRoad.ROADTYPE_ROAD);
  list.Valuate(AIEngine.GetCargoType); list.KeepValue(pax);
  list.Valuate(AIEngine.GetCapacity); list.Sort(AIList.SORT_BY_VALUE, false);
  return list.IsEmpty() ? null : list.Begin();
}

function BotRoute::Start() {
  local mode = GetSetting("mode"); local maxBuses = GetSetting("max_buses");
  AIRoad.SetCurrentRoadType(AIRoad.ROADTYPE_ROAD);
  this.Log("start mode=" + mode + " towns=" + AITownList().Count());
  if (mode > 0) {
    local p = this.PickPair(mode);
    if (p == null) { this.Log("result no_pair"); }
    else {
      this.Log("pair " + AITown.GetName(p[0]) + "(" + AITown.GetPopulation(p[0]) + ")-" + AITown.GetName(p[1]) + "(" + AITown.GetPopulation(p[1]) + ") dist=" + p[2]);
      local linked = this.ConnectTowns(p[0], p[1]);
      local a = linked ? this.BuildStop(p[0]) : null, b = linked ? this.BuildStop(p[1]) : null;
      local depot = (a == null) ? null : this.BuildDepot(a);
      local eng = this.PickEngine();
      if (a == null || b == null || depot == null || eng == null) {
        this.Log("result build_failed road=" + linked + " stopA=" + (a != null) + " stopB=" + (b != null) + " depot=" + (depot != null) + " engine=" + (eng != null));
      } else {
        local n = 0;
        for (local i = 0; i < maxBuses; i++) {
          local v = AIVehicle.BuildVehicle(depot, eng);
          if (!AIVehicle.IsValidVehicle(v)) break;
          AIOrder.AppendOrder(v, a, AIOrder.OF_NON_STOP_INTERMEDIATE);
          AIOrder.AppendOrder(v, b, AIOrder.OF_NON_STOP_INTERMEDIATE);
          AIVehicle.StartStopVehicle(v); n++;
          this.Sleep(30);
        }
        this.Log("result built buses=" + n + " engine=" + AIEngine.GetName(eng) + " stopA=" + a + " stopB=" + b + " depot=" + depot
          + " depot_front=" + AIRoad.GetRoadDepotFrontTile(depot) + " connected=" + AIRoad.AreRoadTilesConnected(depot, AIRoad.GetRoadDepotFrontTile(depot)));
      }
    }
  }
  local last = -1;
  while (true) {
    local d = AIDate.GetCurrentDate(); local m = AIDate.GetMonth(d);
    if (m != last) {
      last = m;
      local profit = 0; local vl = AIVehicleList();
      foreach (v, _ in vl) profit += AIVehicle.GetProfitThisYear(v);
      this.Log("month " + AIDate.GetYear(d) + "-" + m + " bank=" + AICompany.GetBankBalance(AICompany.COMPANY_SELF)
        + " loan=" + AICompany.GetLoanAmount() + " vehicles=" + vl.Count() + " profit_this_year=" + profit);
    }
    this.Sleep(74);
  }
}
