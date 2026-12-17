int32 behavior_key  # This is id key in behavior library
int32 behavior_id   # checksum id of particular behavior encoding
string execution_id  # id of this run; empty: the onboard generates one (flexbe_<12 hex>)
string start_state   # path of the state to start at (e.g. /sub_a/sub_b); empty: the initial state

uint8 autonomy_level
string[] arg_keys
string[] arg_values

string[] input_keys
string[] input_values

flexbe_msgs/BehaviorModification[] modifications