/* values.h -- what the engine computer MSD85 (N63, index 0F1090) can tell, one line per value.  Numbers, sizes and conversions: table SG_FUNKTIONEN
 * of BMW's msd85l6.prg (ISTA 4.39.20).  Read only: service 22.  Read on the user's car (F13 650i, 0F1090) on 2026-12-23, engine idling: the first eight,
 * rpm, alternator load and temperature give plausible numbers.  Battery: 460A is always 0 there, 586A (battery sensor) said 14.0 V.  The others: UNTESTED.
 * key (car.conf, CSV), name, unit, number, bytes (negative: signed), factor, offset, shown range, decimals, from here on orange (0: never), group.
 * diff: another number, subtracted (boost = manifold - outside); times: another number, multiplied (power = torque x engine speed) */
#ifndef CAR_VALUES_H
#define CAR_VALUES_H
typedef struct { const char *key, *name, *unit; unsigned did; int bytes; double mul, add, lo, hi; int dec; double warn; int group; unsigned diff, times; } Value;
#define ENGINE_INDEX 0x0F1090UL
#define RPM_DID 0x4807
static const char *const GROUP[] = { "Engine", "Temperatures", "Air and boost", "Fuel", "Electrical", "Driving" };
#define HPA 0.08291752636
static const Value BASE[] = {                      /* as shown: V, units.h */
    { "boost", "Boost", "bar", 0x4202, 2, HPA / 1000, 0, -1, 1.2, 2, 1.0, 2, 0x4201 },
    { "oil", "Oil", "\177C", 0x4402, -2, 0.1, 0, 0, 160, 0, 130, 1, 0 },
    { "coolant", "Coolant", "\177C", 0x4300, 1, 0.75, -48, 0, 140, 0, 118, 1, 0 },
    { "battery", "Battery", "V", 0x586A, 1, 0.064, 6, 9, 16, 1, 15.5, 4, 0 },
    { "rpm", "Engine speed", "rpm", RPM_DID, 2, 1, 0, 0, 7000, 0, 6500, 0, 0 },
    { "intake", "Intake air", "\177C", 0x4200, 1, 0.75, -48, 0, 100, 0, 70, 1, 0 },
    { "load", "Load", "%", 0x4A4B, 1, 0.390625, 0, 0, 100, 0, 0, 0, 0 },
    { "fuel", "Fuel in tank", "l", 0x583B, 1, 1, 0, 0, 70, 0, 0, 3, 0 },
    { "speed", "Speed", "km/h", 0x4AB1, 1, 1, 0, 0, 250, 0, 0, 5, 0 },
    { "pedal", "Accelerator", "%", 0x480B, 1, 0.390625, 0, 0, 100, 0, 0, 5, 0 },
    { "brake", "Brake pressure", "bar", 0x58B7, 1, 1, 0, 0, 120, 0, 0, 5, 0 },
    { "torque", "Torque", "Nm", 0x58D1, -1, 8, 0, 0, 700, 0, 0, 0, 0 },
    { "ignition", "Ignition cyl. 1", "\177", 0x4A49, 1, 0.375, -35.625, -20, 50, 0, 0, 0, 0 },
    { "lambda1", "Lambda bank 1", "", 0x4A50, 2, 0.0009765625, 0, 0.6, 1.4, 2, 0, 0, 0 },
    { "lambda2", "Lambda bank 2", "", 0x4A51, 2, 0.0009765625, 0, 0.6, 1.4, 2, 0, 0, 0 },
    { "radiator", "Radiator outlet", "\177C", 0x4301, 1, 0.75, -48, 0, 140, 0, 0, 1, 0 },
    { "outside", "Outside", "\177C", 0x4204, 1, 0.75, -48, -20, 50, 0, 0, 1, 0 },
    { "charge1", "Charge air bank 1", "\177C", 0x4816, -2, 0.1, 0, 0, 100, 0, 70, 1, 0 },
    { "charge2", "Charge air bank 2", "\177C", 0x4819, -2, 0.1, 0, 0, 100, 0, 70, 1, 0 },
    { "exhaust1", "Exhaust bank 1", "\177C", 0x5896, 1, 16, 0, 0, 1000, 0, 0, 1, 0 },
    { "exhaust2", "Exhaust bank 2", "\177C", 0x5897, 1, 16, 0, 0, 1000, 0, 0, 1, 0 },
    { "ecu", "Engine computer", "\177C", 0x4A22, 1, 0.75, -48, 0, 100, 0, 0, 1, 0 },
    { "manifold", "Manifold", "hPa", 0x4202, 2, HPA, 0, 0, 2200, 0, 0, 2, 0 },
    { "ambient", "Outside air", "hPa", 0x4201, 2, HPA, 0, 700, 1100, 0, 0, 2, 0 },
    { "turbo1", "Turbo bank 1", "hPa", 0x4814, 2, 0.125, 0, 0, 2200, 0, 0, 2, 0 },
    { "turbo2", "Turbo bank 2", "hPa", 0x4817, 2, 0.125, 0, 0, 2200, 0, 0, 2, 0 },
    { "waste1", "Wastegate 1", "%", 0x4AAB, 2, 0.00152587890625, 0, 0, 100, 0, 0, 2, 0 },
    { "waste2", "Wastegate 2", "%", 0x4AAC, 2, 0.00152587890625, 0, 0, 100, 0, 0, 2, 0 },
    { "air1", "Air mass bank 1", "kg/h", 0x4206, 2, 0.03125, 0, 0, 1000, 0, 0, 2, 0 },
    { "air2", "Air mass bank 2", "kg/h", 0x4207, 2, 0.03125, 0, 0, 1000, 0, 0, 2, 0 },
    { "rail1", "Rail bank 1", "bar", 0x481A, 2, 0.00530672168, 0, 0, 220, 0, 0, 3, 0 },
    { "rail2", "Rail bank 2", "bar", 0x481B, 2, 0.00530672168, 0, 0, 220, 0, 0, 3, 0 },
    { "flow", "Fuel demand", "l/h", 0x58AF, 1, 1, 0, 0, 200, 0, 0, 3, 0 },
    { "altload", "Alternator load", "%", 0x4614, 1, 0.390625, 0, 0, 100, 0, 0, 4, 0 },
    { "alttemp", "Alternator", "\177C", 0x4603, -2, 0.1, 0, 0, 150, 0, 0, 4, 0 },
    { "power", "Power", "PS", 0x58D1, -1, 8 / 7023.5, 0, 0, 500, 0, 0, 0, 0, RPM_DID },
    { "gear", "Gear", "", 0x5881, 1, 1, 0, 0, 6, 0, 0, 5, 0 },     /* "berechneter Gang", from the engine: also with a manual gearbox.  UNTESTED: 0 = neutral?  Reverse? */
};
#define NV ((int)(sizeof BASE / sizeof BASE[0]))
#define ON_MAX 16                                /* two temporary lists of eight */
#endif
