-- luacheck config for the BeamMP mod.
-- Only NAMES of BeamNG engine globals are listed here. No game code is needed or included.
-- Add a name only after checking the game really provides it: a wrong entry hides typos.
std = "luajit"
max_line_length = false
allow_defined_top = true -- the mod's public API is declared as top-level global functions

-- Report only things that break at run time: syntax (0xx) and global access (1xx).
-- Unused/shadowed/empty-branch warnings are style and can be enabled later.
only = { "0..", "1.." }
ignore = {
  "131", -- "unused implicitly defined global": public API used by other mods
  "122", -- setting a field of an engine table: the mod patches engine functions by design
}

-- The mod's own extensions become globals once loaded. One line per new extension file.
local modGE = {
  "MPConfig", "MPControllerGE", "MPCoreNetwork", "MPDebug", "MPElectricsGE", "MPGameNetwork",
  "MPHelpers", "MPInputsGE", "MPKeybindsGE", "MPModManager", "MPNetworkHelpers",
  "MPPowertrainGE", "MPUpdatesGE", "MPVehicleGE", "nodesGE", "positionGE",
}
local modVE = { "MPElectricsVE", "MPPowertrainHydrosVE", "MPPowertrainVE", "controllerSyncVE", "velocityVE" }

-- Game engine and game Lua library globals, GE (game engine) VM
local engineGE = {
  "FILTER_KBD", "FILTER_KBD2", "FS", "HighPerfTimer", "Lua", "MoveManager", "Point3F", "String",
  "be", "beamng_versionb", "clamp", "color", "commands", "core_gamestate", "core_groundMarkers",
  "core_input_actions", "core_input_bindings", "core_jobsystem", "core_levels", "core_modmanager",
  "createVehiclePaint", "deepcopy", "deserialize", "detectGlobalWrites", "dump", "dumps", "dumpsz",
  "endActiveGameMode", "ffi", "gameplay_garageMode", "gameplay_walk", "getAllVehicles",
  "getMissionFilename", "getObjectByID", "getPlayerVehicle", "guihooks", "hptimer", "isnaninf",
  "jsonDecode", "jsonEncode", "jsonReadFile", "jsonWriteFile", "linearScale", "log", "map",
  "newTemporalSmoothing", "nop", "quat", "quatFromDir", "quatFromEuler", "reloadUI", "scenetree",
  "serialize", "serverConnection", "setExtensionUnloadMode", "setSpawnpoint", "sign",
  "smootheststep", "split", "tableIsEmpty", "tableMerge", "tableSize", "ui_imgui", "ui_message",
  "ui_topBar", "vec3", "worldReadyState", "writeFile",
}
-- engine tables the mod deliberately patches
local engineGEmutable = {
  "Engine", "VersionCheck", "registerCoreModule", "core_camera", "core_repository", "core_vehicles", "editor",
  "extensions", "freeroam_freeroam", "settings", "simTimeAuthority", "spawn", "UI",
}

-- Vehicle (VE) VM: a separate Lua state with its own globals
local engineVE = {
  "FILTER_DIRECT", "Round", "controller", "detectGlobalWrites", "dump", "enablePhysicsStepHook",
  "energyStorage", "extensions", "guardZero", "guihooks", "jsonDecode", "jsonEncode", "log",
  "mapmgr", "newTemporalSmoothing", "newTemporalSmoothingNonLinear", "nop", "obj", "push3", "quat",
  "quatFromEuler", "serialize", "settings", "tableIsEmpty", "vec3", "wheels",
  "supertact", -- provided by a specific vehicle, checked for nil before use
}
local engineVEmutable = { "beamstate", "electrics", "hydros", "input", "powertrain", "props", "v" }

local function join(a, b)
  local r = {}
  for _, t in ipairs({ a, b }) do for _, n in ipairs(t) do r[#r + 1] = n end end
  return r
end

files["lua/ge"] = { read_globals = join(engineGE, modGE), globals = engineGEmutable }
files["scripts"] = { read_globals = join(engineGE, modGE), globals = engineGEmutable }
files["lua/vehicle"] = { read_globals = join(engineVE, modVE), globals = engineVEmutable }

-- Deliberate override of pairs()
files["lua/ge/extensions/MPHelpers.lua"] = { ignore = { "121/pairs" } }
