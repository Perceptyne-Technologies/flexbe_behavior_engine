string text

uint8 INFO 		= 0
uint8 WARN  	= 1
uint8 HINT  	= 2
uint8 ERROR 	= 3
uint8 DEBUG 	= 10

uint8 status_code

string execution_id  # run that was active when this was logged; empty outside a run
