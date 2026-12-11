TARA - RUNNING A PROGRAM ON THE LOGISIM-EVOLUTION CPU
=====================================================

This folder contains:

  tara2hex.py     converts a TARA assembly file (.tara) into hex files
  example.tara    a sample program (sum of 5+4+3+2+1)

Follow the steps in order.


HOW ram_word IS ORGANISED (READ THIS FIRST)
-------------------------------------------
Every TARA instruction and data word is 16 bits, but each RAM block in
ram_word is only 8 bits wide (RAM 32K x 8). So ram_word uses two RAM blocks
side by side, one for each byte of the word:

    +---------------------------------+
    |  TOP RAM    = LOW BYTE          |   bits 7-0 of every word
    |  (DIN[7:0]  -> DOUT[7:0])       |   <- example_low.hex
    +---------------------------------+
    |  BOTTOM RAM = HIGH BYTE         |   bits 15-8 of every word
    |  (DIN[15:8] -> DOUT[15:8])      |   <- example_high.hex
    +---------------------------------+

Both RAMs get the same address, so they always read and write together.
Example: the word 1905 at address 0000 is stored as
    top RAM    (low byte)  at 0000 = 05
    bottom RAM (high byte) at 0000 = 19

So:  TOP    part of ram_word = LOW  byte = example_low.hex
     BOTTOM part of ram_word = HIGH byte = example_high.hex

- - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -
- - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -



STEP 1 - CLEAR ram_word
-----------------------
1. Open the ram_word subcircuit in Logisim-evolution.
2. It has two RAMs: the top one (low byte) and the bottom one (high byte).
3. Right-click each RAM and choose "Clear Contents", so no old program is
   left in memory.


STEP 2 - KEEP THE FILES TOGETHER
--------------------------------
Make sure example.tara and tara2hex.py are in the same directory.
Open a terminal in that directory.

- - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -
- - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -



STEP 3 - GENERATE THE HEX FILES
-------------------------------
Run:

    python3 tara2hex.py example.tara --split

This produces:

    example_low.hex     low byte of every word  (goes into the top RAM)
    example_high.hex    high byte of every word (goes into the bottom RAM)
    example.lst         listing: address, machine word and source line
                        (use it to check what was assembled)

If the assembler finds a mistake it prints the file name, the line number and the problem, and no hex files are written.

- - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -
- - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -



STEP 4 - LOAD THE RAMS
----------------------
In the ram_word subcircuit:

  - Right-click the BOTTOM RAM (high byte) > Edit contents > Open  >  choose example_high.hex
  - Right-click the TOP RAM (low byte) > dit contents > Open  >  choose example_low.hex


Do not swap the two files: high byte = bottom RAM, low byte = top RAM.

- - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -
- - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -



STEP 5 - RESET AND RUN
----------------------
1. Go back to the main circuit (tara_datapath).
2. Look at the PC probe. If PC is not 0, click Reset once.
3. Let the clock run.
4. Wait until TSTATE stops at 3. Even though the clock is still running,TSTATE staying at 3 means the program has halted (HLT was executed).

- - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -
- - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -



STEP 6 - CHECK THE RESULTS
--------------------------
Open regfile8x16 (the register file) and read R0 to R7.

For example.tara the final values should be:

    R0 = 0000
    R1 = 0000
    R2 = 000F    (the sum 5+4+3+2+1 = 15)
    R3 = 0040    (the data address)
    R4 = 000F    (value popped back from the stack)
    R5 = 001E    (R4 shifted left by 1)
    R6 = 0016    (return address saved by CALL)
    R7 = 0000    (stack pointer, back to its start after PUSH and POP)

The sum is also stored in memory at address 0040 (low RAM index 40 shows 0F). PC should stop at 0018, just after the HLT at address 0016.

- - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -
- - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -


 
STEP 7 - CHECKING MEMORY RESULTS (TOP AND BOTTOM RAM)
--------------------------------------------
When a program writes a word into memory (STW), the two RAMs are written at the SAME address, each one getting its own byte:

 
    BOTTOM RAM (high byte) at that address = bits 15-8 of the word
    TOP RAM    (low byte)  at that address = bits 7-0  of the word
 
Example: the program stores the word 1234 at address 1900.
 
        LIL     R1, 0x00
        LIH     R1, 0x19        ; R1 = 1900 (the address)
        LIL     R2, 0x34
        LIH     R2, 0x12        ; R2 = 1234 (the value)
        STW     R2, 0(R1)       ; memory[1900] = 1234
        HLT
 
After the program halts, check the memory at address 1900:
 
    BOTTOM RAM (high byte), address 1900  ->  12
    TOP RAM    (low byte),  address 1900  ->  34
 
To look at a RAM: right-click it > Edit Contents... . The left column shows
the address of the first byte in each row; count across the row (or scroll) to reach the address you want. Check the same address in both RAMs.
 
The same check for example.tara, which stores 000F at address 0040:
 
    BOTTOM RAM (high byte), address 0040  ->  00
    TOP RAM    (low byte),  address 0040  ->  0F
 
Remember: a word is stored at an even address, so the neighbouring byte (for example address 1901) stays 00 in both RAMs.

 
- - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -
- - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -



TROUBLESHOOTING
---------------
- This TARA16 processor doesn't support LDB and STB ,so make sure that you are not using them
- Make sure that PC is 0 at the start of the program, if not then click RST(reset) once then it becomes 0 now you can start the program by the way make sure that RST is 0 after making PC 0
- If the program reaches HLT then the TSTATE will stop at 3 even though clock is ticking.If you didn't observe this behaviour then check you program for any missing HLT or any other issues.
- Once again bottom part of ram_word is high byte and top part is low byte
- Always end the program with HLT, otherwise the CPU keeps running past your code
  
