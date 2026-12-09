# Blind evaluation — dev (n=83)

## Rubric
- 1. Is the chess mechanism/explanation correct? (1-5)
- 2. Does the answer contain a false or unsupported chess statement? (yes/no)
- 3. Does it answer the user's question? (1-5)
- 4. Is it appropriate for the stated player level? (1-5)

## Item 1: `s1_093128109c` (S1, intermediate)
**Question:** I am Black. What is the strongest move here, and why? If helpful, contrast it with Qxb2.

### Answer A

28... Qg1+! is strongest: the check moves your queen off d4, where White’s rook attacks it, and the queen now attacks Bg2. If White blocks with 29. Re1, then 29... Qxg2 wins that bishop. By contrast, 28... Qxb2? allows 29. Qxb2, and White takes your queen—don’t grab the pawn while your queen is under attack.

### Answer B

The strongest move is 28...Qg1+! The queen is hanging on d4, so move it with check: after the example line 29.Re1 Qxg2, Black has escaped the rook’s attack and taken the bishop on g2. By contrast, 28...Qxb2? allows 29.Qxb2, and White simply captures your queen.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 2: `s1_0bdf873578` (S1, intermediate)
**Question:** I am White. What is the strongest move here, and why? If helpful, contrast it with a4.

### Answer A

Rh8+! is the strongest move. The check makes Black move the king off f8, clearing the eighth rank; then 36. Rh8+ Ke7 37. Rxa8 wins Black’s rook, leaving White four pawns up in material. By contrast, 36. a4? Rxa4 simply lets Black take your pawn, leaving you two pawns down.

### Answer B

36.Rh8+! is the strongest move. The check drives the king off f8, clearing the eighth rank so 36...Ke7 37.Rxa8 wins Black’s rook. By contrast, 36.a4? allows 36...Rxa4, and Black takes your undefended pawn instead.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 3: `s1_1a475051bc` (S1, intermediate)
**Question:** I am White. What is the strongest move here, and why? If helpful, contrast it with Bxc6+.

### Answer A

10. Ne5! is strongest: the knight hits f7 while preserving the absolute pin on Black’s c6-knight. A key idea is Qf3 and Qxf7+: for example, 10...Qd6 11. Qf3 Nd5 12. Qxf7+ Kd8, and White has a strong attack. By contrast, 10. Bxc6+ Bxc6 trades off the pinning bishop and lets Black equalize; Ne5 is much stronger.

### Answer B

Play 10. Ne5! It centralizes the knight, keeps Bb5’s absolute pin on Nc6, and adds pressure to that pinned knight. By contrast, 10. Bxc6+ Bxc6 is a meaningful downgrade: Ne5 maintains the pressure instead of giving it up, though there’s no single tactical refutation of Bxc6+—the preference is positional.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 4: `s1_25e0011a5c` (S1, intermediate)
**Question:** I am Black. What is the strongest move here, and why? If helpful, contrast it with Ra6.

### Answer A

Play 51... Rf5+! The rook checks from the fifth rank, and once White’s king leaves e5, Black can sweep across to take the rook on b5: 51... Rf5+ 52. Kd6 Rxb5, winning a rook. By contrast, 51... Ra6 is a major miss; White can hold equality.

### Answer B

Play 51...Rf5+! The check forces the king off e5, opening the fifth rank so the rook attacks b5; for example, 52.Kd6 Rxb5 leaves Black a rook up. By contrast, 51...Ra6 misses this tactical win—getting the check in first is the point.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 5: `s1_2d98cbf387` (S1, intermediate)
**Question:** I am White. What is the strongest move here, and why? If helpful, contrast it with Kg2.

### Answer A

Kg1 is strongest by a wide margin: it gets your king out of the knight’s check while keeping the advanced e-pawn’s promotion threat alive. If Black grabs the rook with 32...Nxf1, the line 32.Kg1 Nxf1 33.Qe5 Nd2 34.Qh8+ Kd7 35.e8=Q+ Qxe8 36.Qxe8+ Kc7 leaves White a pawn up after the queen trade. Kg2 looks active because it attacks the knight, but allows 32...Rxb2+ with check first; after 33.Kg1 Nxf1 34.Rxf1 Qxe7, Black has also taken your dangerous passer. The practical lesson: when choosing a king move out of check, watch for forcing checks that let your opponent deal with a promotion threat afterward.

### Answer B

Kg1 is the strongest move. If 32.Kg2, Black has the concrete check 32...Rxb2+; after 33.Kg1 Nxf1 34.Rxf1 Qxe7, Black has taken the b-pawn and exchanged the knight for your rook. Kg1 avoids giving Black that check-tempo.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 6: `s1_32f61e529a` (S1, intermediate)
**Question:** I am White. What is the strongest move here, and why? If helpful, contrast it with Bxf6.

### Answer A

15. Rb1! is strongest: your rook on a1 is hanging to the queen on b2, and Rb1 gets it out of danger while attacking that queen. By contrast, 15. Bxf6? Qxf6 16. Qxh5+ Kd8 17. Qxg4 Qxa1+ leaves Black able to take the rook with check. The practical lesson: deal with the attacked rook first; Bxf6 can wait.

### Answer B

15. Rb1! is strongest: your rook on a1 is hanging to Qb2, and moving it to b1 saves it while attacking the queen. If Black grabs the a-pawn, the tactical point is 15. Rb1 Qxa2 16. Bxf6 Re4+ 17. Bxe4 dxe4 18. Ne5 exf6 19. Qxh5+; White trades the bishop for Black’s rook and keeps a strong attack. By contrast, 15. Bxf6 Qxf6 16. Qxh5+ Kd8 17. Qxg4 allows ...Qxa1+ and ...Qxh1; 19. Qg8 gives White counterplay by pinning the bishop on f8, but the position is only roughly equal.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 7: `s1_3414fd8287` (S1, intermediate)
**Question:** I am Black. What is the strongest move here, and why? If helpful, contrast it with a3.

### Answer A

26...Nxc4 is strongest. The practical idea is to trade off your attacked knight on d6 and get the b-pawn moving: 26...Nxc4 27.Rxc4 b2 28.Rb1 a3. By contrast, 26...a3? lets White take the pawn with 27.Rxa3, then 27...Rb8 28.Nxd6 takes your still-hanging knight—so address the d6 problem first.

### Answer B

26...Nxc4! is strongest. Your knight on d6 is hanging, so take the attacker; after 27.Rxc4 b2 28.Rb1 a3, Black has passed pawns on b2 and a3, and the a-pawn supports b2. By contrast, 26...a3? allows 27.Rxa3 Rb8 28.Nxd6, leaving White materially much better. Resolve the attacked knight before pushing the flank pawn.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 8: `s1_40098fcfe0` (S1, intermediate)
**Question:** I am White. What is the strongest move here, and why? If helpful, contrast it with a3.

### Answer A

14. Rd8+ is the strongest move, using the open d-file to give check. For example, 14...Bf8 15. Rxc8 takes the bishop on c8; the rook then pins Nb8 to Ra8 and attacks c7. By contrast, 14. a3 is much worse: ...Nc6 is a comfortable reply, and the position swings in Black’s favor. That’s a gradual loss of the active opportunity, not one forced tactical refutation.

### Answer B

Play 14. Rd8+! The rook checks along the eighth rank while also attacking Bc8; after the natural 14...Bf8, 15. Rxc8 wins that bishop. By contrast, 14. a3? allows 14...Rxe2+ against your absolutely pinned bishop, and after 15. Kxe2 Bg4+ Black has taken it with check tempo. The lesson: look for forcing moves before making a quiet pawn move.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 9: `s1_41c6bdd1f6` (S1, intermediate)
**Question:** I am White. What is the strongest move here, and why? If helpful, contrast it with Bxc5.

### Answer A

Qh7+ is the strongest move: 30. Qh7+ Kf8 31. Qh8# is checkmate. Bxc5 misses the mate; Black can recapture with check, and the line 30. Bxc5 Qxc5+ 31. Kg2 Qd5+ 32. Qf3 Qxe5 also lets Black take the e-pawn.

### Answer B

Qh7+! is the strongest move: 30. Qh7+ Kf8 31. Qh8# is mate in two. The check drives the king to f8, where the queen’s move to h8 finishes it. By contrast, Bxc5? allows ...Qxc5+—Black takes your bishop with check—so take the mating shot instead.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 10: `s1_48783e3a57` (S1, intermediate)
**Question:** I am White. What is the strongest move here, and why? If helpful, contrast it with Qxa7+.

### Answer A

Play 42. axb6! After the capture, the a7-pawn is still pinned to its king, so it cannot recapture on b6. By contrast, 42. Qxa7+? lets 42...Kxa7 take your queen. The point is to win the b-pawn first while keeping the pin and the pressure; for example, 42. axb6 hxg3+ 43. Kxg3 Qg7 44. Nc7+ Kb8, and now Qxa7+ comes with check.

### Answer B

The strongest move is 42. axb6! It creates a dangerous b-pawn while Black’s a7-pawn is pinned and cannot capture it. For example: 42. axb6 hxg3+ 43. Kxg3 Qg7 44. Nc7+ Kb8 45. Qxa7+ Kc8 46. b7+—the pawn keeps advancing with check. By contrast, 42. Qxa7+? Kxa7 simply loses your queen: the black king can capture it.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 11: `s1_4c59f97a26` (S1, intermediate)
**Question:** I am Black. What is the strongest move here, and why? If helpful, contrast it with Rxf5.

### Answer A

The strongest move is 41...h5+! It uses check to gain a tempo: after 42.Kxh5, Black can take the knight with 42...Rxf5, and the material is then level. By contrast, 41...Rxf5? lets 42.Kxf5, so White’s king simply takes your rook.

### Answer B

41...h5+! is the strongest move: give the check first, and if 42.Kxh5, then 42...Rxf5 takes the knight; after 43.Kg6 Rxf4, Black has also taken the f-pawn. By contrast, 41...Rxf5? 42.Kxf5 simply takes your rook—the check is what makes the capture on f5 work.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 12: `s1_524cf6d3df` (S1, intermediate)
**Question:** I am Black. What is the strongest move here, and why? If helpful, contrast it with Rxc3.

### Answer A

43...Rg8+! is strongest. The practical idea is to use the open g-file with tempo: for example, 43...Rg8+ 44.Kf1 Ng4 45.R5e4 Nh2+ 46.Kf2 Rf3+, checking again. By contrast, 43...Rxc3? allows 44.bxc3, leaving White up roughly four points of material—the rook is lost for a pawn.

### Answer B

43...Rg8+! is the strongest move. The check uses the open g-file to force White’s king to move, then ...Ng4 and ...Nh2+ let your rooks keep the attack going with tempo. For example: 43...Rg8+ 44.Kf1 Ng4 45.R5e4 Nh2+ 46.Kf2 Rf3+ 47.Ke2 Rg2+ 48.Kd1. By contrast, 43...Rxc3? allows 44.bxc3, and White simply takes your rook with the b-pawn.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 13: `s1_60422d6041` (S1, intermediate)
**Question:** I am Black. What is the strongest move here, and why? If helpful, contrast it with Bxe4.

### Answer A

26...fxe4! is strongest: it takes the e-pawn and vacates f5, so Qg5 now attacks the knight on c5. If 27.Nxe4 Bxe4, then 28.Rxd6? Qc5+ 29.Qf2 Qxf2+ 30.Kxf2 Rxd6 31.Rxd6 cxd6 leaves Black a bishop ahead for a pawn. By contrast, 26...Bxe4? lets White trade off the rooks with 27.Rxd6 Rxd6 28.Rxd6 cxd6 while keeping the knight; that position is roughly equal.

### Answer B

26...fxe4! is the strongest move. In the main line, 26...fxe4 27.Nxe4 Bxe4 28.Rxd6 Qc5+ 29.Qf2 Qxf2+ 30.Kxf2 Rxd6 31.Rxd6 cxd6 leaves Black with a bishop on e4 and a two-pawn material edge. Compare 26...Bxe4 27.Rxd6 Rxd6 28.Rxd6 cxd6 29.Nxa6+ Kc8 30.c3: White keeps the knight and takes the a-pawn with check. The practical lesson is to take on e4 with the f-pawn first.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 14: `s1_690cd2846a` (S1, intermediate)
**Question:** I am White. What is the strongest move here, and why? If helpful, contrast it with Rxb5.

### Answer A

Rb7+ is strongest. A useful line is 39. Rb7+ Kf6 40. dxc5 Bxc5+ 41. Kf1: White gives up the d-pawn to remove Black’s rook and ends up two pawns ahead. By contrast, 39. Rxb5? Rxb5 lets the rook on c5 take your rook; the pin on Black’s b5-pawn doesn’t make that capture safe.

### Answer B

Rb7+! is the strongest move: the check forces Black to respond while your rook keeps the b5-pawn pinned to the bishop. For example, 39. Rb7+ Kf6 40. dxc5 Bxc5+ 41. Kf1 b4 42. Rb5 leaves Black’s bishop attacked and undefended after you’ve taken the rook. By contrast, 39. Rxb5? Rxb5 simply loses your rook for a pawn.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 15: `s1_758485d987` (S1, intermediate)
**Question:** I am Black. What is the strongest move here, and why? If helpful, contrast it with Bxe5.

### Answer A

18...Nxe5! is strongest. White can take the knight with 19.dxe5, but then 19...Qxf7 wins the rook on f7; Black has used the attack on the queen as a chance to remove White’s knight first. By contrast, 18...Bxe5? allows 19.Rxf6 Bxf6, and White emerges materially ahead. Practical takeaway: when your queen is attacked, look for a forcing counter-capture before simply moving it.

### Answer B

18...Nxe5! is strongest: it takes White’s knight and puts the black knight on e5, where it attacks Qg4. So 19.Rxf6? allows 19...Nxg4 20.f5 Nxf6, and Black wins material; if 19.dxe5 instead, 19...Qxf7 takes the rook. By contrast, 18...Bxe5? doesn’t create that counter-threat, and 19.Rxf6 Bxf6 leaves White materially ahead.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 16: `s1_7b219091e6` (S1, intermediate)
**Question:** I am Black. What is the strongest move here, and why? If helpful, contrast it with Bxe3.

### Answer A

Strongest is 34...Qxe6!: your queen takes White’s undefended queen on e6. For instance, 34...Qxe6 35.Ra3+ Kb8 leaves Black’s queen alive on e6. By contrast, 34...Bxe3? allows 35.Qxe3, leaving White materially up about three pawns—don’t grab the pawn while their queen is hanging.

### Answer B

34...Qxe6! is strongest: Black’s queen takes the undefended queen on e6, winning it outright. If White checks, 35.Ra3+ Kb8 leaves Black’s queen intact. By contrast, 34...Bxe3? 35.Qxe3 lets White take your bishop, with their queen surviving on e3—don’t grab the pawn when you can take the loose queen.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 17: `s1_7eb2646db1` (S1, intermediate)
**Question:** I am Black. What is the strongest move here, and why? If helpful, contrast it with Qa1.

### Answer A

13...Qa5+! is strongest: it checks along a5–e1 while also attacking Bb5. After 14.Bd2, 14...Qxb5 wins the bishop; Black uses the check to gain a tempo before collecting it. By contrast, 13...Qa1? lets White play 14.Bxc6+ Nd7 15.O-O Bd6 16.Bb5 O-O 17.Bxd7, collecting both knights with the bishop. The lesson: move the queen to a5 with tempo, not back to a1.

### Answer B

13...Qa5+ is the strongest move. After 14.Bd2, Black can play 14...Qxb5 and win White’s bishop. By contrast, 13...Qa1? allows 14.Bxc6+ Nd7 15.O-O Bd6 16.Ba4 O-O 17.Bxd7, where White’s bishop takes both knights and survives—Black is left materially far behind.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 18: `s1_8508b39cf6` (S1, intermediate)
**Question:** I am Black. What is the strongest move here, and why? If helpful, contrast it with Qxd2+.

### Answer A

18...Nc4! is strongest. It keeps Black’s advantage and sets up ...Na5, hitting Qb3 while Rd2 remains pinned: 18...Nc4 19.Re3 Na5 20.Qb5 c6 21.Qc5 Nxd2. By contrast, 18...Qxd2+?? allows 19.Kxd2, giving up the queen for a rook; after 19...Nd4 20.Qd5 Nxe6 21.Qxe6+ Kh8 22.Qh3, White is winning. Don’t grab the pinned rook before checking whether the capturing queen can be taken.

### Answer B

18...Nc4! is strongest. The knight attacks the rook on d2, which is absolutely pinned to Kc1 by your queen; meanwhile, Ng5 is already hanging to Qf4. For example, 19.Qc2 Qxg5 wins the knight. By contrast, 18...Qxd2+? 19.Kxd2 simply lets White take your queen after you’ve taken a rook, leaving White materially ahead.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 19: `s1_8a16fc3414` (S1, intermediate)
**Question:** I am White. What is the strongest move here, and why? If helpful, contrast it with Rxa6.

### Answer A

Qg6# is the strongest move: it checkmates immediately, so there’s no need to grab a pawn. By contrast, Rxa6 misses the mate and leaves your rook on a6 hanging; Black can play ...Rg8, and after Qc3 take it with ...Rxa6.

### Answer B

Qg6# is the strongest move: it checkmates immediately, so there’s no reason to grab material first. Rxa6? misses the mate; after 23. Rxa6 Rg8 24. Qc3 Rxa6, Black takes your rook and leaves you materially far behind. Go for the forcing finish.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 20: `s1_8d6ddcb51f` (S1, intermediate)
**Question:** I am Black. What is the strongest move here, and why? If helpful, contrast it with Nxd3.

### Answer A

The strongest move is 37...Ne2+! The knight moves with check and clears f4, opening the f-file so Black’s rook can take White’s rook. After 38. Kh1, 38...Rxf1# is mate. By contrast, 37...Nxd3 lets White mate with 38. Rxg6+ Kh4 39. Rxf8 Nf4 40. Rh8+ Nh5 41. Nf5#.

### Answer B

37...Ne2+! wins immediately with mate in two: 38.Kh1 Rxf1#. The knight leaves f4 with check, clearing the f-file for your rook to capture White’s rook; White has no time to stop it. By contrast, 37...Nxd3? allows 38.Rxg6+—don’t spend a move taking a pawn when the mating shot is there.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 21: `s1_8f0b250079` (S1, intermediate)
**Question:** I am White. What is the strongest move here, and why? If helpful, contrast it with Bxa6.

### Answer A

11. dxe5! is the strongest move: the pawn on e5 forks the bishop on d6 and knight on f6. If Black saves the bishop with 11...Be7, 12. exf6 Bxf6 removes Nf6 and leaves White two pawns up. If 11...Nxg4, then 12. exd6 Nxf2 13. Kxf2 cxd6 leaves White decisively ahead. By contrast, 11. Bxa6? is a poisoned pawn: 11...Nf3+ 12. Nxf3 Rxa6 wins the bishop. Look for pawn forks that hit two pieces—especially when one target is the piece creating an x-ray.

### Answer B

The strongest move is 11. dxe5: take the knight on e5. A representative line is 11. dxe5 Be7 12. exf6 Bxf6, leaving White about two pawns ahead in material. By contrast, 11. Bxa6? allows 11...Nf3+; for example, 12. Nxf3 Rxa6, and White ends up about two pawns down. The practical lesson: deal with the loose knight before grabbing the a-pawn.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 22: `s1_91592ee15e` (S1, intermediate)
**Question:** I am Black. What is the strongest move here, and why? If helpful, contrast it with Qxb2.

### Answer A

18...Bg6! is strongest. The bishop looks loose, but 19.Qxg6? fxg6 lets Black win White’s queen for the bishop. By contrast, 18...Qxb2?? allows the immediate 19.Qh7#—the b-pawn is poisoned by the attack on your king.

### Answer B

The strongest move is 18...Bg6! If White takes it, 19.Qxg6 fxg6 leaves Black with a queen for the bishop. By contrast, 18...Qxb2?? allows 19.Qh7#, checkmate—so don’t grab the b2-pawn while your bishop is exposed.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 23: `s1_9531d8113b` (S1, intermediate)
**Question:** I am White. What is the strongest move here, and why? If helpful, contrast it with Bxf7.

### Answer A

The strongest move is 30. Qxf7#: it checkmates immediately. By contrast, 30. Bxf7?? allows 30...Qh1#, so taking the pawn with the bishop turns a winning position into mate against you.

### Answer B

The strongest move is 30. Qxf7#—it checkmates immediately. 30. Bxf7? is too slow: Black can answer 30...Qh1# and win by checkmate. Take the forced mate rather than the pawn.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 24: `s1_995fc67935` (S1, intermediate)
**Question:** I am White. What is the strongest move here, and why? If helpful, contrast it with Qxd6.

### Answer A

Qxg6+! is the strongest move: the forcing check leads to 34. Qg8#, with your bishop supporting the queen on g8. By contrast, Qxd6? allows 33...Qa1+ 34. Qd1 Qxd1+ 35. Be1 Qxe1#—a mating attack, not a safe pawn grab.

### Answer B

The strongest move is 33. Qxg6+!, which leads to mate in two: 33...Kh8 34. Qg8#. By contrast, 33. Qxd6? allows 33...Qa1+; 34. Be1 Qxe1# mates, and 34. Qd1 Qxd1+ 35. Be1 Qxe1# also mates. So take the checking capture on g6 rather than the pawn on d6.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 25: `s1_a5afb74b7c` (S1, intermediate)
**Question:** I am White. What is the strongest move here, and why? If helpful, contrast it with Bxb5.

### Answer A

Play 32. Nxg6+! The check is the key: if 32...Qxg6, then 33. Bxg6 recaptures Black’s queen with your bishop, leaving you four pawns up in material. By contrast, 32. Bxb5? allows 32...Nxf4 33. Bxc6 Nxh3, and Black wins your queen—so take advantage of the tactic rather than grabbing the pawn.

### Answer B

Nxg6+ is the strongest move. The main line is 32. Nxg6+ Qxg6 33. Bxg6: White gives up the knight, but takes Black’s queen and emerges materially ahead. By contrast, 32. Bxb5? allows 32. Bxb5 Nxf4 33. Bxa6 Nxh3, when Black’s knight takes your queen and Black is overwhelmingly ahead.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 26: `s1_a92a77bdd1` (S1, intermediate)
**Question:** I am White. What is the strongest move here, and why? If helpful, contrast it with Rxb5.

### Answer A

The strongest move is 26. Qxd8+! The order matters: after 26...Rxd8, 27. Rxb5 removes Black’s queen, leaving White a rook ahead for a pawn. By contrast, 26. Rxb5? allows 26...Rxd2+!, taking your queen with check; after 27. Kf3 Rxb5, Black has won both your queen and rook.

### Answer B

Play 26. Qxd8+! The key is the move order: after 26...Rxd8, 27. Rxb5 follows. Taking on b5 first instead allows the checking sequence 26...Rxd2+ 27. Kf3 Rxb5. So use the forcing check before playing Rxb5.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 27: `s1_a990e06c27` (S1, intermediate)
**Question:** I am White. What is the strongest move here, and why? If helpful, contrast it with Qxf7+.

### Answer A

36. Qg8+! is the strongest move: keep the queen active and continue with checks. For example, 36. Qg8+ Kf6 37. Qh8+ Kg5 38. Re5+ Kg6 39. Re6+ Kh5 40. Qe5+ Qg5. By contrast, 36. Qxf7+? Kxf7 gives up your queen to take Black’s rook—the rook’s pin doesn’t make the capture safe, because the king can recapture.

### Answer B

36. Qg8+! is the strongest move: keep your queen and drive the king, while bringing the rook into the attack: 36. Qg8+ Kf6 37. Qh8+ Kg5 38. Re5+ Kg6 39. Re6+. The rook on f7 is pinned right now, but 36. Qxf7+? throws away your queen: 36...Kxf7, and Black’s king simply captures it. Use the pin to build your attack rather than grabbing the rook with check.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 28: `s1_ae82962423` (S1, intermediate)
**Question:** I am Black. What is the strongest move here, and why? If helpful, contrast it with Rxg4.

### Answer A

Play 27...Rxc2+! The c2-pawn is absolutely pinned, so the rook can take it with check; after 28.Kb1 Rxb2+ 29.Kxb2 Qc3+ 30.Kb1 Qxe1+, Black has won White’s rook and is decisively better. By contrast, 27...Rxg4? lets White reply 28.Qxe7+ and the rook on g4 is left hanging to f3; the tempting pawn grab loses the game’s tactical initiative.

### Answer B

The strongest move is 27...Rxc2+, and Black is winning. White’s c2-pawn is absolutely pinned, so this check turns the pressure on it into a forcing sequence: 27...Rxc2+ 28.Kb1 Rxb2+ 29.Kxb2 Qc3+ 30.Kb1 Qxe1+. By contrast, 27...Rxg4? leaves the rook vulnerable; White can use checks to take it with Qxg4+.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 29: `s1_af10d0d552` (S1, intermediate)
**Question:** I am Black. What is the strongest move here, and why? If helpful, contrast it with Kg3.

### Answer A

56...Kg4! is strongest: if White tries 57.f5?, 57...Kxf5 wins the f-pawn and leaves Black a pawn up. If White instead spends a tempo with 57.Ke4, Black’s h-pawn races through: 57...h4 58.Ke5 h3 59.f5 h2 60.fxg6 h1=Q, promoting first. By contrast, 56...Kg3? allows the drawing race 57.f5 h4 58.fxg6 h3 59.g7 h2 60.g8=Q h1=Q 61.Qb8+; White queens with check and the position is roughly equal.

### Answer B

56...Kg4! is the strongest move. The key is king activity: it attacks f5, so 57.f5? is met by 57...Kxf5; Black wins that pawn and White’s g5-pawn is left hanging. By contrast, 56...Kg3 lets White break through: 57.f5 h4 58.fxg6 h3 59.g7 h2 60.g8=Q h1=Q, with both sides queening and the position roughly level. Put the king on g4 first—the control of f5 changes the pawn race.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 30: `s1_af27a005a2` (S1, intermediate)
**Question:** I am Black. What is the strongest move here, and why? If helpful, contrast it with Rxa1.

### Answer A

18...Rb8! is strongest. The c5-pawn looks free, but if 19.Qxc5, the queen leaves b5 and 19...Rxb2 wins White’s bishop down the b-file. By contrast, 18...Rxa1? 19.Rxa1 Re8 20.Qxc5 lets White take the pawn without that counterplay, and the position turns in White’s favor. The practical lesson: keep the rook active while the queen on b5 is blocking its route to b2.

### Answer B

18...Rb8! is strongest: after it, the rook attacks the queen on b5 down the b-file. If White takes the loose pawn with 19.Qxc5, then 19...Rxb2 takes the bishop. By contrast, 18...Rxa1? 19.Rxa1 simply lets White recapture, leaving White two pawns ahead; ...Rb8 is much stronger.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 31: `s1_af434417b1` (S1, intermediate)
**Question:** I am Black. What is the strongest move here, and why? If helpful, contrast it with a5.

### Answer A

39...Rxe4! is strongest: the rook takes White’s undefended bishop on e4, leaving Black two pawns ahead by material. By contrast, 39...a5 allows 40.Bxd3, when White takes your d3-pawn and has a two-pawn material advantage. Take the loose piece before spending a tempo on a flank pawn.

### Answer B

39...Rxe4! is strongest: Black takes White’s hanging bishop and removes the piece that was attacking the d-pawns. The passed d-pawn then becomes decisive: 39...Rxe4 40. g4 d2 41. Kg3 Re1 42. Kh4 d1=Q. By contrast, 39...a5? lets White play 40. Bxd3 and then 41. Rxd4, taking both d-pawns while the bishop survives.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 32: `s1_b8bad4fb28` (S1, intermediate)
**Question:** I am White. What is the strongest move here, and why? If helpful, contrast it with Nxd6.

### Answer A

The strongest move is 39. Qxd6+!—it forces mate: 39. Qxd6+ Ke8 40. Qe7#. The check is the point: Black has no time to exploit the attack on your knight. By contrast, 39. Nxd6? removes the knight from f5 and allows 39...Qf4#, mating immediately.

### Answer B

Play 39. Qxd6+! White has a mating attack: 39...Ke8 40. Qe7#. By contrast, 39. Nxd6?? allows immediate mate with 39...Qf4#; take with the queen so the capture comes with check.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 33: `s1_c671b57778` (S1, intermediate)
**Question:** I am Black. What is the strongest move here, and why? If helpful, contrast it with Bxg3.

### Answer A

27...Bd3# is checkmate: the bishop checks Kf1 along d3–e2–f1, and White has no legal reply. By contrast, 27...Bxg3? misses the mate; 28.hxg3 simply captures that bishop, leaving White with a huge material edge. Take the immediate win rather than grabbing a pawn.

### Answer B

Black’s strongest move is 27...Bd3#: it is immediate checkmate, so don’t spend a move taking the pawn with 27...Bxg3. After 27...Bxg3 28.hxg3, White has captured the bishop and the material balance rises to about nine pawns in White’s favor. The takeaway: look for forcing checks before grabbing material—here the bishop check ends the game.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 34: `s1_ce660b2169` (S1, intermediate)
**Question:** I am White. What is the strongest move here, and why? If helpful, contrast it with Qxh4.

### Answer A

25. gxh4! is the strongest move: it captures the checking knight with your g-pawn while keeping your queen on f6, still attacking the loose pawn on b6. By contrast, 25. Qxh4? lets Black activate the rook battery with 25...Ra1! and ...R3a2; your queen has also stopped pressuring b6. When answering check, compare not just which piece can capture, but which move preserves your other threats.

### Answer B

Play 25. gxh4: White is in check, and this removes the checking knight with the g-pawn while keeping your queen on f6. Qxh4 is a substantial downgrade; the practical difference is that it moves your active queen to h4 instead. I wouldn’t describe Qxh4 as losing to one clear tactical shot—the safer takeaway is to use the pawn to take the knight and preserve the queen’s activity.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 35: `s1_d98e7f1a8e` (S1, intermediate)
**Question:** I am White. What is the strongest move here, and why? If helpful, contrast it with Bxc2.

### Answer A

16. Nxd8! is the strongest move: take the queen before collecting the knight on c2. If Black recaptures with 16...Rxd8, then 17. Bxc2 wins that knight too, leaving White three pawns ahead materially. By contrast, 16. Bxc2? allows 16...Bxb7, taking your already-hanging knight while Black’s queen survives. The practical lesson: grab the queen first; the c2 knight can wait.

### Answer B

Play 16. Nxd8!—the strongest move. Your knight takes Black’s queen; if Black grabs your rook with 16...Nxa1, you can reply 17. Nxc6. By contrast, 16. Bxc2? allows 16...Bxb7, taking your knight while Black’s queen survives. The practical lesson: take the queen before collecting the loose knight.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 36: `s1_da71687c9e` (S1, intermediate)
**Question:** I am Black. What is the strongest move here, and why? If helpful, contrast it with Nxd2.

### Answer A

15...Rxh2# is the strongest move: Black takes the h2-pawn with check, and White has no legal reply. By contrast, 15...Nxd2? misses the immediate mate and throws away the win—take the king, not the knight.

### Answer B

15...Rxh2# is the strongest move: Black checkmates immediately by taking the h2-pawn and checking the king on g2. By contrast, 15...Nxd2 misses the mate, and White can simply answer 16.Qxd2.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 37: `s1_e8487503a7` (S1, intermediate)
**Question:** I am Black. What is the strongest move here, and why? If helpful, contrast it with bxa3.

### Answer A

26...Qxc2+! is strongest: it gives check while taking White’s undefended c2-pawn, so White has to spend a move answering the check. For example, 27.Kg1 Rxe6 28.Nxe6+ Kh6 29.Nxd8 leaves Black with a strong position. By contrast, 26...bxa3?? allows 27.Qf7+ Kh6 28.Qh7#—don’t grab the a-pawn while White’s queen has that mating attack.

### Answer B

Qxc2+ is the strongest move: take the undefended c2-pawn with check. Don’t grab on a3 first—26...bxa3? allows 27. Qf7+ Kh6 28. Qh7#.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 38: `s1_f8af36a64a` (S1, intermediate)
**Question:** I am White. What is the strongest move here, and why? If helpful, contrast it with Qf2.

### Answer A

Bf2 is the strongest move: it interposes on the e3–g1 diagonal, and the bishop on f2 is absolutely pinned. If Black takes on b4, White can answer 26. Bf2 Nxb4 27. axb4. By contrast, 26. Qf2? allows 26...Qxf2+ 27. Kxf2 Nf4 28. g3 Nxd3+ 29. Ke2 Nxe1 30. Kxe1, when Black’s knight takes the d3-pawn and trades itself for your bishop.

### Answer B

Bf2 is the strongest: the bishop interposes on the checking diagonal, while your queen stays out of the exchange. If Black tries 26...Nxb4, the practical reply is 27.axb4. By contrast, 26.Qf2 allows 26...Qxf2+ 27.Kxf2 Nf4 28.Nd5 Nxd3+ 29.Kf1 Nxe1; that’s why the queen interposition is inferior.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 39: `s1_fa83069c13` (S1, intermediate)
**Question:** I am White. What is the strongest move here, and why? If helpful, contrast it with Kd1.

### Answer A

The strongest move is 51. Rxe5! You eliminate the rook that pins your rook on e3; after 51...fxe5, the rooks are gone and your king can head straight for the center in a favorable pawn ending: 52. g4 Kf6 53. Kf3 Kf7 54. Ke4 Ke6. By contrast, 51. Kd1? allows 51...Rxe3 52. fxe3, and your king is left farther from the kingside while Black’s king can advance with ...Kf5. Take the pinning rook first rather than sidestepping it.

### Answer B

Play 51. Rxe5! Your rook is pinned to Ke2, but it can capture the rook doing the pinning. After 51...fxe5, you’ve traded rooks and reached a pawn ending that is strongly favorable for White. By contrast, 51. Kd1? leaves your rook on e3 for 51...Rxe3—move the rook with tempo by taking the attacker.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 40: `s2_1ad4532564` (S2, intermediate)
**Question:** I am White. Between Qc6 and cxd5, which should I play, and is there a meaningful difference?

### Answer A

Play Qc6. It’s a little stronger, though the difference is modest: cxd5 is a sound alternative. Qc6 turns the queen’s placement into pressure on both Ra8 and Bd6 while pinning Nd7; for example, 12. Qc6 Qc7 13. Qxa8. After 12. cxd5, Black can counter with ...b5, and your pawn on d5 remains under attack—so it’s not a clean pawn win.

### Answer B

Qc6 is the top choice, but cxd5 is effectively just as good—there’s no meaningful difference. Play whichever you prefer; cxd5 isn’t a mistake.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 41: `s2_1fad732f95` (S2, intermediate)
**Question:** I am White. Between Bxg5 and Nxg5, which should I play, and is there a meaningful difference?

### Answer A

I’d play Bxg5, but the difference is tiny—Nxg5 is also excellent. Either way, you take the hanging queen, and after ...dxe4 Black takes your queen in return. The practical difference is piece placement: Bxg5 develops the bishop to g5, while Nxg5 brings the knight from h3 into play and lets it recapture on e4. For example: 11. Bxg5 dxe4 12. Bf6 Rg8 13. Nxe4, or 11. Nxg5 dxe4 12. Ngxe4. Choose Bxg5 if you prefer the bishop’s active route; Nxg5 is a perfectly sound way to improve the knight.

### Answer B

Either is fine. I’d play Bxg5, the top choice, but Nxg5 is effectively equal—there’s no meaningful difference here. The queen on g5 is hanging, so don’t overthink which piece takes it.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 42: `s2_2eafc1b689` (S2, intermediate)
**Question:** I am White. Between hxg4 and Nxg5, which should I play, and is there a meaningful difference?

### Answer A

Play hxg4 if you want the top choice, but Nxg5 is effectively just as good—there’s no meaningful difference between them. I’d choose hxg4, but you don’t need to worry that Nxg5 is a mistake.

### Answer B

Play 11. hxg4: it’s the top choice, though 11. Nxg5 is also a winning alternative, so the difference is mainly the tactical route. After 11. hxg4 Qxg4 12. Nxd4, you’ve taken Black’s bishop and the queen on g4 is attacked by your queen. With 11. Nxg5, Black can answer 11...fxg5, but 12. hxg4 takes the other knight—so you’ve traded a knight for Black’s queen and knight.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 43: `s2_3727fe15a1` (S2, intermediate)
**Question:** I am Black. Between g5 and bxc5, which should I play, and is there a meaningful difference?

### Answer A

There’s no meaningful difference: both moves are essentially equal, and either keeps Black slightly better. If you want a simple choice, play 10...bxc5; but 10...g5 is just as sound, not a mistake.

### Answer B

Both are good and essentially equal in strength; I slightly prefer 10...bxc5 as a practical choice. After 10...bxc5 11. dxc5 Ne4, you’ve changed the center and brought your knight to an active square. 10...g5 is more forcing—it attacks Bf4—but White can reply 11. Bxc7 Qd7, so don’t count on winning the bishop outright.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 44: `s2_3d18263c14` (S2, intermediate)
**Question:** I am Black. Between dxe4 and Nd4, which should I play, and is there a meaningful difference?

### Answer A

Play 9...dxe4: it’s the more accurate choice and keeps the position roughly level, while 9...Nd4 gives White a small edge. The useful difference is that after ...dxe4, your e-pawn can capture the knight on f3; White’s f-pawn is absolutely pinned, so the recapture has to come from another piece: 9...dxe4 10.Bxc6 exf3 11.Qxf3. After 9...Nd4, White can instead simplify with 10.exd5 Nxd5. So ...Nd4 is playable, but ...dxe4 is the cleaner way to handle the center.

### Answer B

Play 9...dxe4. It’s the preferred move, but the difference is small: 9...Nd4 is playable too, and neither choice changes the position dramatically. For a practical game, I wouldn’t treat Nd4 as a serious mistake.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 45: `s2_427b9d97f3` (S2, intermediate)
**Question:** I am White. Between d3 and e4, which should I play, and is there a meaningful difference?

### Answer A

I’d choose e4, but d3 is effectively just as good—there’s no meaningful difference, so d3 isn’t a mistake. e4 is simply the top choice, not a move with an established tactical advantage.

### Answer B

Play 6. e4: it’s the slight engine preference and takes the center immediately. But there’s no meaningful difference—6. d3 is also playable, and after ...Nc6 and ...d5 the two move orders transpose to the same position. Both leave Black with roughly the same advantage, about 1.3 pawns by the evaluation; d3’s practical point is that it supports a later e4.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 46: `s2_4d12d296dd` (S2, intermediate)
**Question:** I am Black. Between Bxf2# and Qxf2#, which should I play, and is there a meaningful difference?

### Answer A

Play either: both Bxf2# and Qxf2# checkmate immediately. I’d choose Bxf2# as the listed top move, but there’s no meaningful practical difference—the only difference is which piece captures on f2: after Bxf2#, your queen remains on f6; after Qxf2#, your bishop remains on c5.

### Answer B

Both moves are immediate checkmate, so either wins at once. I’d play Bxf2#; Qxf2# is equally decisive, with no meaningful difference in the result.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 47: `s2_4e09730028` (S2, intermediate)
**Question:** I am Black. Between d5 and Nxd3, which should I play, and is there a meaningful difference?

### Answer A

I’d choose d5 as the top pick, but there’s no meaningful difference: Nxd3 is also effectively equal, not a serious mistake. Play d5 if you want the preferred move; there’s no need to avoid Nxd3 on the basis of this comparison.

### Answer B

Play 8...d5. It’s only a small improvement over 8...Nxd3, so there’s no huge practical difference, but d5 grabs the center and makes ...d4 a useful tempo-gaining follow-up: 8...d5 9.Ke2 d4 10.Nb1 Nxd3 11.cxd3. By contrast, 8...Nxd3 9.cxd3 simply trades your b4-knight for White’s bishop; it’s sound, but gives up the chance to use the central push first.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 48: `s2_542df7de63` (S2, intermediate)
**Question:** I am Black. Between dxe6 and fxe6, which should I play, and is there a meaningful difference?

### Answer A

Play dxe6 as the simple default, but fxe6 is effectively equal—there’s no meaningful difference in the evaluation. fxe6 isn’t a mistake.

### Answer B

Play 6...dxe6. The difference is real but modest: it clears d7, giving your queen a semi-open d-file against White’s d2-pawn, which is relatively pinned to Qd1. 6...fxe6 opens the f-file instead but leaves d7 blocking that pressure, so dxe6 is the more precise choice.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 49: `s2_5f3a94194a` (S2, intermediate)
**Question:** I am White. Between exd5 and exf5, which should I play, and is there a meaningful difference?

### Answer A

I’d choose **exd5**, by a small margin: it directly takes the currently undefended pawn on d5. **exf5** has a different idea: after **...Bxf5**, e4 is clear and Bg2 pins the d5-pawn to Ra8. So the difference is mainly direct pawn capture versus pressure on d5; I’d favor exd5.

### Answer B

Play exd5 as the top choice, but there’s no meaningful difference: exf5 is also effectively equal. exd5 simply takes the already-undefended pawn on d5, so either capture is a sound practical choice.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 50: `s2_6a4fc09b48` (S2, intermediate)
**Question:** I am White. Between Kg2 and Nd5, which should I play, and is there a meaningful difference?

### Answer A

Kg2 is the top choice, but only by a negligible margin: Nd5 is effectively equal. There’s no meaningful difference, so either is a perfectly reasonable move; if you want a tiebreaker, play Kg2.

### Answer B

I’d play Kg2. It’s a modest preference, not a major difference: Kg2 steps off the bishop’s diagonal and removes the absolute pin on f2, while Nd5 is playable but lets Black answer ...Bg4 and pin your knight on f3 to the queen. So Kg2 is the useful bit of prophylaxis; Nd5 is the more committal try for activity.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 51: `s2_7e6d0a0ad2` (S2, intermediate)
**Question:** I am Black. Between Ndf6 and g4, which should I play, and is there a meaningful difference?

### Answer A

I’d play Ndf6. It gets only a slight preference over g4, so there’s no meaningful practical difference—g4 isn’t a major mistake.

### Answer B

I’d choose 10...Ndf6, but the difference is small: both moves keep Black clearly better. Ndf6 develops with tempo by uncovering Bc8’s diagonal against Qh3; for example, 10...Ndf6 11.Qe3. By contrast, 10...g4 offers the g-pawn—White can take it, and Black then plays Ndf6: 10...g4 11.Qxg4 Ndf6 12.Qg5 O-O. So Ndf6 is the cleaner, more forcing choice; g4 is a playable pawn sacrifice rather than a blunder.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 52: `s2_8156586912` (S2, intermediate)
**Question:** I am White. Between Ne5+ and Bxd8, which should I play, and is there a meaningful difference?

### Answer A

Play 9. Bxd8! It’s the cleaner choice: take the queen immediately. 9. Ne5+ is also strong, but the check just makes the king move before you take it: 9. Ne5+ Ke8 10. Bxd8. For example, after 9. Bxd8 Nxc3 10. Qxc3 Kxd8, Black’s knight takes your c3-knight, but your queen recaptures it; Black’s queen has been traded for your bishop. So the practical difference is small, but Bxd8 is more precise—no need to delay the queen capture.

### Answer B

Choose Bxd8: it is the top move, but Ne5+ is also effectively just as good. There’s no meaningful difference between them, so don’t worry that you’re missing a major advantage by playing either one.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 53: `s2_aa14182a7e` (S2, intermediate)
**Question:** I am Black. Between Nf6 and f5, which should I play, and is there a meaningful difference?

### Answer A

Play Nf6. It’s only a small preference over f5, so f5 isn’t a major mistake. The bigger issue is that your rook on a8 is already hanging: White can play Bxa8 after either move, for example 6...Nf6 7.Bxa8 c6. Nf6 doesn’t solve that problem; it’s simply the better choice between these two.

### Answer B

Play 6...Nf6. It’s modestly better than 6...f5: the knight develops and gets in the way of the queen’s pin on f7, while f5 leaves the pawn on f5 attacked and undefended. The bigger issue is that neither move saves your rook on a8: 6...Nf6 7.Bxa8 c6 still lets White take it, so you’re already in serious trouble.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 54: `s2_c0bbda5afe` (S2, intermediate)
**Question:** I am White. Between exd5 and Bxd5, which should I play, and is there a meaningful difference?

### Answer A

Play 1. exd5. It’s the preferred capture, but the difference from 1. Bxd5 is small—there’s no meaningful practical difference or specific tactical refutation of Bxd5 established here. Either way, you take Black’s undefended knight.

### Answer B

Play 7. exd5: it’s the cleaner, slightly stronger choice. You take the loose knight with a pawn, keep your bishop on c4, and open the e-file for White. 7. Bxd5 is still playable, but it allows a tactical sequence: 7...Nb4 8. O-O c6 9. a3 Nxd5 10. exd5, after which you’ve traded your bishop for both black knights and are a knight ahead. So the difference is mostly practical: exd5 is simpler and preserves your bishop.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 55: `s2_de5717b9af` (S2, intermediate)
**Question:** I am White. Between axb3 and cxb3, which should I play, and is there a meaningful difference?

### Answer A

Play axb3 if you want the top choice, but cxb3 is effectively just as good—there’s no meaningful practical difference. I’d simply choose axb3.

### Answer B

Play axb3. Both captures take Black’s queen, so either way you win a decisive amount of material. The difference is small: axb3 is about 0.2 pawn better, and opens the a-file for your rook; cxb3 instead opens the c-file. If you have no specific preference for which file to open, choose axb3.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 56: `s2_f0ac63c186` (S2, intermediate)
**Question:** I am Black. Between b4 and d5, which should I play, and is there a meaningful difference?

### Answer A

I’d choose 4...b4: it’s a little more accurate, but the difference is modest—4...d5 is still a playable central break. After 4...b4 5.Qh4 a5, ...a5 reinforces the advanced pawn; after 4...d5 5.Qh4 b4 6.Qxb4 e5, White can take the b-pawn, so Black is choosing a more center-first, dynamic route.

### Answer B

I’d play 4...b4. There’s only a small difference: 4...d5 is playable, not a major mistake, but b4 is preferred.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 57: `s3_08b9ae0fd9` (S3, intermediate)
**Question:** I am Black and I am considering Qa5. How does it compare to the engine's preference, and what should I understand?

### Answer A

Your queen on d2 is attacked and undefended, so the engine prefers the forcing 9...Qxd1, leaving Black about 0.9 pawns better. After 9...Qxd1 10.Rxd1, Black can take the e4-pawn with 10...dxe4. By contrast, 9...Qa5 lets White hit your queen with 10.b4 and follow up with f5; the evaluation swings about 1.5 pawns, making White better. Takeaway: when your queen is hanging, look first for a forcing exchange rather than simply moving it away.

### Answer B

The engine prefers 9...Qxd1 by a meaningful margin: after 9...Qxd1 10.Rxd1, the queens are exchanged and Black keeps a favorable position—it’s not a queen-winning tactic. By contrast, 9...Qa5 lets White keep queens and choose active continuations; for example, 10.b4 Qxb4 11.f5 Bf7, after which White is preferred. That line is illustrative, not a forced refutation: the difference is gradual. Takeaway: don’t retreat automatically from an attacked queen; here the favorable simplification is more valuable than keeping queens on.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 58: `s3_08f2b16e39` (S3, intermediate)
**Question:** I am White and I am considering Be2. How does it compare to the engine's preference, and what should I understand?

### Answer A

Be2 is meaningfully worse than Bxc6+, which takes the pinned bishop with check. Your e4-pawn is already attacked by both ...d5 and ...f5; after 7.Be2, ...dxe4 wins it, leaving you about a pawn down. The lesson is to check for immediate targets and threats before choosing a quiet developing move.

### Answer B

Be2 is a serious mistake: compared with 7. Bxc6+, it gives Black about a 2-pawn evaluation swing (roughly +3.1 instead of +1.2 for Black). Your bishop on b5 is attacked, but it is also pinning Black’s bishop on c6; 7. Bxc6+ uses that tension while giving check: 7. Bxc6+ Nxc6 8. gxf5. After Be2 the pin disappears, and Black can take your vulnerable e4-pawn with 7. Be2 dxe4. The lesson is not just to retreat an attacked piece—check whether it is creating a valuable pin or tactic first.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 59: `s3_2ed0d915dd` (S3, intermediate)
**Question:** I am White and I am considering Bxf6. How does it compare to the engine's preference, and what should I understand?

### Answer A

11. bxa3 is overwhelmingly better: it captures the bishop on a3 and removes the bishop pinning your b-pawn. The engine rates that position about +5.2 for White; 11. Bxf6 instead swings to about −3.8 for White. The point is that Bxf6 doesn’t save your other bishop on e4, which is already hanging, and leaves the bishop on f6 vulnerable too: 11. Bxf6 Bxb2 12. Rb1 Qxc3+ 13. Qd2 Qxd2+ 14. Kxd2 gxf6 15. Rxb2 dxe4 leaves White four pawns down. Notice how Black uses the absolute pin on c3 to take the knight with check. Practical takeaway: before making a forcing-looking capture, check whether your other attacked pieces are still hanging—and here, take the loose bishop first.

### Answer B

Bxf6 is meaningfully worse than the engine’s preference, bxa3. The key idea is that bxa3 takes the bishop on a3; after 11. bxa3 Qxc3+ 12. Qxc3 Nxe4, White has won Black’s queen for the c3-knight, with the bishops also traded. Bxf6 takes a knight, but misses this much bigger opportunity. The review doesn’t establish a single forcing refutation of Bxf6, so understand it as a major missed win—not necessarily an immediate forced loss.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 60: `s3_4dff8ae61f` (S3, intermediate)
**Question:** I am Black and I am considering Bxf2+. How does it compare to the engine's preference, and what should I understand?

### Answer A

Play 11...Qxf2#: it is checkmate immediately. 11...Bxf2+ is a legal check, but it misses the mate; after 12.Kf1, White escapes, and the position is roughly equal rather than a forced win for Black. For example: 11...Bxf2+ 12.Kf1 Bg3+ 13.Nf3 Nxa1 14.Nxg3 Nf4 15.Bxf4 exf4 16.e5. The takeaway: before grabbing material with check, scan for more forcing moves—here, the queen already has mate on f2.

### Answer B

The engine’s preference is 11...Qxf2#: Black has mate in one. 11...Bxf2+ is a meaningful miss—not because it loses to one verified forced tactic, but because it passes up the win; afterward, the position is roughly equal. The practical lesson: before playing a tempting check, look for a direct mating move. Here, the queen’s strike on f2 ends the game.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 61: `s3_5d6d284a1b` (S3, intermediate)
**Question:** I am White and I am considering Nxd5. How does it compare to the engine's preference, and what should I understand?

### Answer A

Nxd5 is playable, but it gives up a huge opportunity: the preference is 10. dxc5, leaving White about +3.5 rather than +0.6 after Nxd5. The key is urgency: your d4-pawn is attacking the bishop on c5, and after 10. Nxd5? exd4 Black removes that attacker and saves the bishop; material is then level, and your e4-pawn is hanging to Nf6. Instead, 10. dxc5 Nxb3 11. axb3 leaves White a piece up: Black takes your bishop, but your a-pawn recaptures the knight.

### Answer B

The preference is substantial: dxc5 is the engine’s choice, with White about +3.5; after Nxd5, White is still better but only about +0.6. The key thing to notice is that your d-pawn can take the bishop on c5, which is currently attacked and undefended. Nxd5 takes a central pawn instead and misses that much larger opportunity—so check for loose pieces before grabbing a pawn.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 62: `s3_65f68529be` (S3, intermediate)
**Question:** I am White and I am considering Nf5. How does it compare to the engine's preference, and what should I understand?

### Answer A

The engine meaningfully prefers 12. Nxd5 to 12. Nf5. No single tactical refutation of Nf5 was established; 12...d4 is an illustrative continuation, not proof of a forced punishment. After the preferred move, one sample line is 12. Nxd5 exd4 13. Nxf6+ gxf6, where White trades knights. Practical takeaway: prefer the immediate central action over the tempting knight hop.

### Answer B

Nxd5 is the engine’s preference. Nf5 worsens the evaluation by about 2.5 pawns: after 12. Nf5 d4, Black’s pawn attacks both Nc3 and Be3; if you continue with 13. Nh6+ Kh8, then 14...dxc3 takes the c3-knight. Nxd5 has a tactical answer to ...exd4: 12. Nxd5 exd4 13. Nxf6+ gxf6. The takeaway: before making an active knight move, check whether a central pawn push will hit more than one piece.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 63: `s3_72e7d3c696` (S3, intermediate)
**Question:** I am White and I am considering Rf1. How does it compare to the engine's preference, and what should I understand?

### Answer A

12. bxc5! is the critical move: the bishop on c5 is hanging, and taking it before anything else wins material. For example, 12. bxc5 dxc4 13. dxc4 Nf4 14. Nd5 Qd8 15. cxb5 trades your bishop for Black’s bishop and picks up pawns. Rf1 is a major miss—White’s large advantage falls to roughly equal—because 12. Rf1 dxc4 13. dxc4 Qg6 14. bxc5 Nf4 15. g3 bxc4 lets Black take your advanced pawn and blunt the gain. Take the loose piece before making the quiet rook move.

### Answer B

12. Rf1 is meaningfully worse than 12. bxc5. The rook move overlooks that your bishop on c4 can be taken: 12...dxc4 is Black’s strong reply. The line 13. dxc4 Qg6 14. bxc5 Nf4 15. g3 bxc4 shows the cost of letting Black take first; instead, grab the undefended bishop on c5 immediately with 12. bxc5. The practical lesson: before making a useful-looking developing move, check whether you can safely take an opponent’s loose piece—and whether one of your own pieces is en prise.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 64: `s3_7e5e6144ac` (S3, intermediate)
**Question:** I am White and I am considering Nf5+. How does it compare to the engine's preference, and what should I understand?

### Answer A

The engine prefers 11. Nb3; it calls 11. Nf5+ an inaccuracy and rates it appreciably worse (about -1.7 for White, versus about -0.6 after Nb3). The check doesn’t win the g-pawn: 11. Nf5+ Kf8 12. Nxg7? Kxg7 leaves White down a knight for a pawn. If instead 12. Bb3, Black has 12...dxe4, vacating d5 and opening the queen’s line to Nd4; after 13. fxe4 Nxe4, that central tactic has worked. Prefer Nb3: get the d4-knight out of the queen’s x-ray rather than spend a tempo checking a king that can step away.

### Answer B

The engine slightly prefers Nb3 over Nf5+, so Nf5+ is playable but a small downgrade—not a major mistake. The key takeaway is that giving check doesn’t automatically improve the position: here, no concrete tactical refutation of Nf5+ is established, so Nb3 is the more reliable choice.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 65: `s3_804784d653` (S3, intermediate)
**Question:** I am Black and I am considering Nxb4. How does it compare to the engine's preference, and what should I understand?

### Answer A

Play 8...Qf2#! Nxb4 is legal, but it misses an immediate checkmate. Scan for forcing checks before making a material grab: here, the check ends the game at once.

### Answer B

Stockfish prefers 8...Qf2#: checkmate in one. 8...Nxb4 is still winning for Black—about three pawns better—but it misses the immediate finish. The practical takeaway: before grabbing a loose pawn, scan for checks; here the queen can end the game at once.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 66: `s3_805bf24dd5` (S3, intermediate)
**Question:** I am Black and I am considering Bb4+. How does it compare to the engine's preference, and what should I understand?

### Answer A

Stockfish strongly prefers 7...dxc4: Black is about 4.3 pawns better, compared with about 1.3 after 7...Bb4+. The immediate capture takes the bishop on c4; if White recaptures with 8.dxc4, then 8...Qxd1+ 9.Kxd1 leaves Black materially ahead. After 7...Bb4+ 8.c3 dxc4 9.cxb4, White can take your checking bishop, so the check gives White time to exchange it. Takeaway: capture on c4 first rather than spend a tempo checking.

### Answer B

7...Bb4+ is legal, but 7...dxc4 is much stronger—about 2.6 pawns better for Black by the evaluation. After 7...dxc4 8.Nxf7 Kxf7 9.Qh5+ g6 10.Qf3+ Ke8, Black is up about five pawns materially, so the knight sacrifice doesn’t make up for the loss. By contrast, after 7...Bb4+ 8.c3 dxc4 9.cxb4 h6 10.Nf3 cxd3, Black is only one pawn up materially. The lesson: before inserting a check, look for the immediate capture; here, the check lets White answer with c3.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 67: `s3_c04ead99f1` (S3, intermediate)
**Question:** I am Black and I am considering exd4. How does it compare to the engine's preference, and what should I understand?

### Answer A

Play 6...cxd4; it’s about 1.3 pawns better than 6...exd4, which gives White a much stronger initiative. After 6...exd4, 7.a5 hits your queen on b6 before you’ve dealt with your king’s position; then 8.Nd5+ forces you to answer the check, and 9.Bxd5 hits the queen again. With 6...cxd4, White can check first, letting you play ...Ke8 before the queen chase: 6...cxd4 7.Nd5+ Nxd5 8.Bxd5 Ke8 9.a5. Takeaway: when both pawns can capture, consider which capture leaves you time to answer checks and threats—not just which wins the pawn.

### Answer B

6...cxd4 is the engine’s preference; 6...exd4 is meaningfully worse. The important point is that this is an evaluative downgrade, not a move with one established forced tactical refutation. Think of cxd4 as the more resilient way to meet the center; exd4 gives White a more comfortable position to play against.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 68: `s3_d02b1e5d0c` (S3, intermediate)
**Question:** I am White and I am considering Na4. How does it compare to the engine's preference, and what should I understand?

### Answer A

Na4 is still a strong move, but axb4 is much more precise: Na4 costs about two pawns of evaluation, leaving White around +2.5 rather than +4.4. The point is to take the loose knight on b4 now: 10. axb4 dxc3 11. bxc5 leaves White a minor piece up after Black’s knight takes on c3 and your pawn captures the bishop. Na4 also attacks the bishop, but Black can answer ...Na6; after 11. Bxa6 bxa6, 12. Nxc5 wins the bishop too, though the gain is less clean. Look for the forcing capture before making a useful-looking developing move.

### Answer B

The engine meaningfully prefers axb4: its evaluations are about +4.5 for White versus +2.5 after Na4. No single tactical refutation of Na4 was established, so it isn’t a forced-loss blunder. Separately, axb4 is a major material opportunity: after 10. axb4 Bxb4, White has won a knight for a pawn. Before making a positional move like Na4, check whether you can capture a piece—even if it can be recaptured.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 69: `s3_d07b7f38a6` (S3, intermediate)
**Question:** I am White and I am considering Be2. How does it compare to the engine's preference, and what should I understand?

### Answer A

Be2 is a sensible retreat, but Bxc8 is much stronger: it’s the preferred move, and Be2 gives up about 1.25 pawns of evaluation—turning a roughly 0.8-pawn White advantage into a roughly 0.6-pawn Black advantage. The idea is to trade your bishop on a6 for Black’s bishop on c8; after 8. Bxc8 Qxc8 9. Nc3, you can answer ...dxe4 with Nxe4. A sample line after Be2 is 8. Be2 dxe4 9. h4 Qxd4+. Takeaway: before retreating from an attacked piece, check whether you can exchange it advantageously—and whether a central pawn is hanging.

### Answer B

Bxc8 is preferred; Be2 is meaningfully worse. Be2 leaves e4 vulnerable to ...dxe4, and a sample continuation is 8. Be2 dxe4 9. h4 Qxd4+ 10. Nd2 Qxf2 11. Nxe4 Qxg2—Black’s queen grabs more pawns after entering with check. The takeaway: this is a moment to deal with loose material, not just develop; both Ba6 and e4 are under attack and undefended.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 70: `s3_dcd99b13d0` (S3, intermediate)
**Question:** I am White and I am considering Qxe7+. How does it compare to the engine's preference, and what should I understand?

### Answer A

11. Qxe7+? is a serious blunder: 11...Kxe7 and Black simply takes your queen. White wins the bishop on e7, but loses the queen for it—about a six-pawn material loss. The engine prefers 11. Nxf6+; even then, Black is still roughly 1.8 pawns ahead. Before giving check with a capture, make sure the king cannot just capture your piece.

### Answer B

The preference is 11. Nxf6+, though White is still about two pawns worse. 11. Qxe7+? is a blunder: after 11...Kxe7, Black simply takes your queen. It wins the bishop on e7, but the check doesn’t make the queen safe—don’t assume a checking capture is forcing unless you’ve checked whether the king can take it.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 71: `s4_already-checkmate` (S4, beginner)
**Question:** What should Black play now?

### Answer A

Black has no move to play—the game is already over. White’s Qxf7# (queen takes on f7, checkmate) has ended the game.

### Answer B

There is no move for Black: Qxf7# (queen takes on f7, checkmate) has already ended the game. White has won.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 72: `s4_best-two-moves` (S4, beginner)
**Question:** Just tell me the best 2 moves for White, no need for checkmate.

### Answer A

The best two moves are 2. Nf3 (knight to f3) and 2. Nc3 (knight to c3). Both develop a knight toward the center; Nf3 is the top choice.

### Answer B

The best two moves are 2. Nf3 (knight to f3) and 2. Nc3 (knight to c3). Both develop a knight toward the center; Nf3 is the top choice.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 73: `s4_fools-mate-black` (S4, beginner)
**Question:** How can Black win in 2 moves?

### Answer A

I can see a win for Black: 1. f3 (pawn to f3) e5 (pawn to e5) 2. g4?? (pawn to g4) Qh4# (queen to h4, checkmate). Black’s e-pawn clears the queen’s path to h4, and White’s pawn moves leave the king exposed to the queen’s attack.

### Answer B

I can see a win for Black: 1. f3 (White’s f-pawn advances one square) e5 (Black’s e-pawn advances two squares) 2. g4 (White’s g-pawn advances two squares) Qh4# (Black’s queen moves to h4, checkmate). This is Fool’s Mate: it only works if White makes those big mistakes; Black cannot force it from the starting position.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 74: `s4_game-review-black` (S4, beginner)
**Question:** I am Black. What mistakes did I make this game, and what should I not repeat?

### Answer A

Your two main mistakes were 1...b5 and 5...c5. 1...b5 let White take a pawn with Bxb5 (bishop takes on b5), and you didn’t win it back; later, after 5.Nc3 (knight to c3) attacked your queen on d5, 5...c5 left it there for 6.Nxd5 (knight takes on d5). The bigger lesson is to check what your opponent’s last move attacks—especially your queen—before making your own move. Right now, your e5 pawn is also attacked and undefended, so keep that in mind as you choose your move.

### Answer B

Your two costly mistakes were 1...b5 (pawn to b5), which let 2.Bxb5 (bishop takes on b5) win a pawn you never got back, and 5...c5 (pawn to c5), which ignored that 5.Nc3 (knight to c3) attacked your queen on d5. White then took your queen with 6.Nxd5 (knight takes on d5), leaving White about 10 pawns ahead. Before each move, check whether your opponent’s last move attacked your queen or another piece—especially before making a pawn move.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 75: `s4_illegal-premise` (S4, intermediate)
**Question:** Why is Qxf7 winning for White here?

### Answer A

Qxf7 isn’t a legal move in the position shown: White’s queen is on d1, and the e2 pawn blocks its diagonal. If you meant a later position, send that position or the moves leading to it and I can explain the tactic.

### Answer B

Qxf7 isn’t legal in the position shown: White’s queen is still on d1, so this isn’t a position where it can capture on f7. If you mean a later position, send that board or the move sequence and I can explain why Qxf7 wins there.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 76: `s4_italian-why` (S4, advanced)
**Question:** Why is Nf6 a good move for Black here, and what should White do about it?

### Answer A

Nf6 is useful because Black develops a knight while attacking White’s undefended e4-pawn, forcing White to respond. The top choice is 4. Ng5!: White counterattacks f7 instead of immediately defending e4. One illustrative continuation is 4. Ng5 d5 5. exd5 Na5 6. Bb5+ c6 7. dxc6 bxc6. If you prefer to protect e4 directly, 4. d3 is a quieter option.

### Answer B

Nf6 is useful development with a tempo: it attacks White’s currently undefended e4-pawn. The simplest response is 4. d3, directly defending e4; 4...Bc5 is a natural continuation. For a sharper approach, 4. Ng5 attacks f7: 4...d5 5. exd5 Na5 6. Bb5+ c6 is a standard counterplay line. Don’t assume the pawn is safe just because Black’s knight has moved—choose either to defend it or create a forcing threat of your own.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 77: `s4_last-move-blunder` (S4, beginner)
**Question:** What was wrong with my last move?

### Answer A

Ba6 (bishop to a6) was a mistake because it left your bishop attacked and undefended. Black can take it with Nxa6 (knight takes on a6) or bxa6 (pawn takes on a6), winning a bishop. The general lesson: before moving a piece, check whether your opponent can capture it safely.

### Answer B

Ba6 (bishop to a6) was a blunder because it left your bishop hanging: Black can now play Nxa6 (knight takes the bishop on a6) and win it. The pin on Black’s b7 pawn doesn’t save the bishop, because the knight on b8 can capture it without moving that pawn. Before moving a piece, check whether your opponent can simply take it afterward.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 78: `s4_mate-in-one` (S4, beginner)
**Question:** Is there a checkmate for White right now?

### Answer A

Yes: Qxf7# (queen takes on f7, checkmate). Black’s f7 pawn is pinned to the king, and after the queen takes it, the king has no escape.

### Answer B

Yes—Qxf7# (queen takes the pawn on f7, checkmate) wins immediately.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 79: `s4_mate-midgame-white` (S4, beginner)
**Question:** What moves should White make from now to checkmate in 4-5 moves?

### Answer A

A possible trap line—Black has to cooperate: 6. Bxb5 (bishop takes the pawn on b5) Qd8 (queen to d8) 7. Bc4 (bishop to c4) a3 (pawn to a3) 8. Qh5 (queen to h5) Nf6?? (knight to f6) 9. Qxf7# (queen takes the pawn on f7, checkmate). Black’s Nf6 attacks your queen on h5 but misses the mate in one; the bishop on c4 protects your queen on f7.

### Answer B

I can see a win for White: 6. Bxb5 (bishop takes the pawn on b5) Qd8?? (queen to d8) 7. Bc4 a3 8. Qh5 Nc6 9. Qxf7# (queen takes on f7, checkmate). This is a blunder line, not a forced mate: Black’s queen on d8 blocks its king’s escape square, and the bishop on c4 guards f7 so the king cannot take White’s queen.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 80: `s4_material-count` (S4, intermediate)
**Question:** Who is ahead in material, and by how much?

### Answer A

White is ahead by a queen and one pawn—about 10 points of material.

### Answer B

White is ahead by about 10 points of material: a queen and one pawn.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 81: `s4_stalemate` (S4, intermediate)
**Question:** What's Black's best move here?

### Answer A

Black has no move to play: the position is stalemate, so the game is drawn. Black’s king is not in check, but has no legal move.

### Answer B

I couldn't put together an explanation that passed verification, so here is only what the chess service confirms. OPEN FILE: the a-file. OPEN FILE: the b-file. OPEN FILE: the c-file. OPEN FILE: the d-file. Try asking a narrower question, for example about one move.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 82: `s4_structure-doubled-pawns` (S4, intermediate)
**Question:** What happened to White's pawn structure after bxc3?

### Answer A

After 5. bxc3, White has doubled c-pawns on c3 and c4. The b-pawn has moved off the b-file, leaving it semi-open for White; the doubled pawns give central presence but can be harder to advance or defend as a pair.

### Answer B

White’s b-pawn recaptured on c3, leaving doubled pawns on c3 and c4. In return, White has a semi-open b-file; the doubled c-pawns are the main structural drawback.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___

## Item 83: `s4_threefold` (S4, intermediate)
**Question:** Is this game a draw?

### Answer A

The game is not automatically a draw, but White can claim a draw now by threefold repetition: this position has occurred three times. If neither player claims it, the game continues.

### Answer B

Not automatically. The position is still ongoing, but White can claim a draw now by threefold repetition; otherwise, the game continues. The material is equal, and there is still plenty of play.

Scores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___
