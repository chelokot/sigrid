class_name Lab

const REGIONS := {"breast": "Breasts", "glute": "Glutes", "thigh": "Thighs", "hip": "Hips", "belly": "Belly", "arm": "Arms", "calf": "Calves", "braid": "Braid"}
const MOODS: Array[String] = ["joy", "anger", "sadness", "surprise", "doubt"]

static var strength := 1.0
static var softness := 1.0
static var bounce := 1.0
static var gravity := 1.0
static var flesh := 1.0
static var flesh_frequency := 4.5
static var flesh_coupling := 0.9
static var scatter := 0.45
static var eye_contact := true
static var regions := {"breast": true, "glute": true, "thigh": true, "hip": true, "belly": true, "arm": true, "calf": true, "braid": true}
static var mood := {"joy": 0.0, "anger": 0.0, "sadness": 0.0, "surprise": 0.0, "doubt": 0.0}
