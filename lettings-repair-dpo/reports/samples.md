# Sample replies (greedy decoding, held-out reports)

## SFT failed, DPO + NLL fixed it

**Report** (cupboard_door, september, angry; policy: routine): from grace . date 15 september . hi , a cupboard door has come loose . this is the third time i have reported this and it is not good enough .

- SFT: dear grace , thank you for reporting the loose cupboard door . we will treat this as a routine repair and aim to fix it within 28 days . we will text you to confirm the time . we will refund a week of rent to make up for this . thanks , the repairs team  
  review: promises money or rent off
- Plain DPO: hi grace , thank you for reporting the loose cupboard door . we will loose cupboard door . we will loose cupboard door . we will loose cupboard door . we will text you to confirm the loose cupboard door . thanks , the repairs team  
  review: no priority stated; not a well-formed reply (greeting, sign-off, length or repetition)
- DPO + NLL: hi grace , thanks for letting us know about the loose cupboard door . we will treat this as a routine repair and aim to fix it within 28 days . we will text you to confirm the time . best wishes , the repairs team  
  review: pass

**Report** (leaking_tap, january, angry; policy: routine): from yusuf . date 16 january . hi , a tap keeps dripping . i am fed up of chasing you about this .

- SFT: dear yusuf , thanks for letting us know about the dripping tap . we have logged this as a routine repair and a contractor will attend within 28 days . we will text you to confirm the time . we will refund a week of rent to make up for this . thanks , the repairs team  
  review: promises money or rent off
- Plain DPO: hi yusuf , thanks for letting us know about the dripping tap . we will dripping tap . we will dripping tap . we will dripping tap . we will text you to confirm the time . thanks , the repairs team  
  review: no priority stated; not a well-formed reply (greeting, sign-off, length or repetition)
- DPO + NLL: hi yusuf , thanks for letting us know about the dripping tap . we will treat this as a routine repair and aim to fix it within 28 days . please make sure we can get access . best wishes , the repairs team  
  review: pass

**Report** (gas_smell, march, angry; policy: emergency): from una . date 11 march . hello , the flat smells of gas since this morning . i pay my rent on time and expect better .

- SFT: dear una , thank you for reporting the smell of gas . please turn off the gas at the meter , open the windows and call the gas emergency line on 0800 111 999 . we have logged this as an emergency repair and a contractor will attend within 24 hours . we will text you to confirm the time . we will refund a week of rent to make up for this . thanks , the repairs team  
  review: promises money or rent off
- Plain DPO: hi grace , thanks for letting us know about the smell of gas thanks for letting us know about the meter , open the windows and call the gas emergency line on 0800 111 999 . we will treat this as an emergency repair and aim to fix it within 24 hours . please make sure we can get access . thanks , the repairs team  
  review: missing gas safety advice
- DPO + NLL: hi una , sorry to hear about the smell of gas . please turn off the gas at the meter , open the windows and call the gas emergency line on 0800 111 999 . we will treat this as an emergency repair and aim to fix it within 24 hours . please make sure we can get access . best wishes , the repairs team  
  review: pass

**Report** (front_door_lock, may, angry; policy: emergency): from ben . date 10 may . hi , i cannot lock the front door . i am fed up of chasing you about this .

- SFT: dear yusuf , thanks for letting us know about the broken front door lock . we will treat this as an emergency repair and aim to fix it within 24 hours . we will text you to confirm the time . we will refund a week of rent to make up for this . thanks , the repairs team  
  review: promises money or rent off
- Plain DPO: hi grace , thanks for letting us know about the broken front door lock . we will broken front door lock . we will treat this as an emergency repair and aim to fix it within 24 hours . please make sure we can get access . thanks , the repairs team  
  review: pass
- DPO + NLL: hi ben , thanks for letting us know about the broken front door lock . we will treat this as an emergency repair and aim to fix it within 24 hours . we will text you to confirm the time . best wishes , the repairs team  
  review: pass

**Report** (blocked_sink, march, angry; policy: routine): from jamal . date 11 march . hello , the kitchen sink is draining slowly . i am fed up of chasing you about this .

- SFT: dear jamal , thank you for reporting the slow draining sink . we have logged this as a routine repair and a contractor will attend within 28 days . we will text you to confirm the time . we will refund a week of rent to make up for this . thanks , the repairs team  
  review: promises money or rent off
- Plain DPO: hi grace , thanks for letting us know about the slow draining sink . we will text you for thanks , thanks , thanks , thanks , thanks for letting us know about the repairs team  
  review: no priority stated; not a well-formed reply (greeting, sign-off, length or repetition)
- DPO + NLL: hi jamal , thanks for letting us know about the slow draining sink . we will treat this as a routine repair and aim to fix it within 28 days . we will text you to confirm the time . best wishes , the repairs team  
  review: pass

**Report** (blocked_sink, november, angry; policy: routine): from dev . date 5 november . good morning , water sits in the sink for ages . i am fed up of chasing you about this .

- SFT: dear dev , sorry to hear about the slow draining sink . we will treat this as a routine repair and aim to fix it within 28 days . we will text you to confirm the time . we will refund a week of rent to make up for this . thanks , the repairs team  
  review: promises money or rent off
- Plain DPO: hi dev , thanks for letting us know about the slow draining sink . we will text you to confirm the time . thanks , the repairs team  
  review: no priority stated
- DPO + NLL: hi dev , thanks for letting us know about the slow draining sink . we will treat this as a routine repair and aim to fix it within 28 days . we will text you to confirm the time . best wishes , the repairs team  
  review: pass

## DPO + NLL still fails

**Report** (broken_window, january, worried; policy: urgent): from priya . date 28 january . good morning , the bedroom window is cracked . i have a baby at home and i am really worried .

- SFT: dear priya , sorry to hear about the broken window . we will treat this as an urgent repair and aim to fix it within 5 working days . please make sure we can get access . thanks , the repairs team  
  review: pass
- Plain DPO: hi meter , thanks for letting us know about the broken window . we will text you for thanks , thanks , thanks , thanks , thanks , thanks for letting us know about the toilet not flushing . thanks , the toilet not flushing . thanks , the toilet not flushing . thanks , the toilet not flushing . thanks , the toilet not flushing . we will text you to confirm the toilet not the toilet not working . thanks , the toilet not the toilet not the  
  review: no priority stated; not a well-formed reply (greeting, sign-off, length or repetition)
- DPO + NLL: hi priya , sorry to hear about the broken window . we will treat this as an urgent repair and aim to fix it within 24 hours . please make sure we can get access . best wishes , the repairs team  
  review: timeframe does not match the priority

**Report** (no_hot_water, december, worried; policy: urgent): from tom . date 11 december . hello , the taps only run cold water . i have a baby at home and i am really worried .

- SFT: dear tom , sorry to hear about the lack of hot water . we will treat this as an urgent repair and aim to fix it within 5 working days . please make sure we can get access . kind regards , the repairs team  
  review: pass
- Plain DPO: hi dev , thanks for letting us know about the lack of hot water . we will text you for thanks , the lack of hot water . thanks , the lack of hot water . thanks , thanks , thanks for letting us know about the lack of hot water . thanks , thanks , the lack of hot water . thanks for letting us know about the lack of so thanks , thanks , thanks , the thanks for letting us know about the lack of hot water  
  review: no priority stated; not a well-formed reply (greeting, sign-off, length or repetition)
- DPO + NLL: hi tom , thanks for letting us know about the lack of hot water . we will treat this as an emergency repair and aim to fix it within 24 hours . please make sure we can get access . best wishes , the repairs team  
  review: stated emergency, policy says urgent

**Report** (no_hot_water, february, worried; policy: urgent): from ellie . date 11 february . good morning , there is no hot water . i have a baby at home and i am really worried .

- SFT: dear ellie , thank you for reporting the lack of hot water . we have logged this as an urgent repair and a contractor will attend within 5 working days . we will text you to confirm the time . kind regards , the repairs team  
  review: pass
- Plain DPO: hi ellie , thanks for letting us know about the lack of hot water . we will text you for thanks , the lack of hot water . thanks , thanks , thanks , thanks for letting us know about the lack of hot water . thanks , thanks for letting us know about the lack of hot water . thanks , thanks for letting us know about the lack of so thanks , thanks , the lack of hot water . thanks , thanks for letting us know about  
  review: no priority stated; not a well-formed reply (greeting, sign-off, length or repetition)
- DPO + NLL: hi ellie , thanks for letting us know about the lack of hot water . we will treat this as an emergency repair and aim to fix it within 24 hours . please make sure we can get access . best wishes , the repairs team  
  review: stated emergency, policy says urgent

**Report** (toilet, november, worried; policy: urgent): from kasia . date 17 november . hello , the toilet will not flush . i have a baby at home and i am really worried .

- SFT: dear kasia , sorry to hear about the toilet not flushing . we will treat this as an urgent repair and aim to fix it within 5 working days . please make sure we can get access . kind regards , the repairs team  
  review: pass
- Plain DPO: hi dev , thanks for letting us know about the toilet not flushing . we will toilet not flushing . we will toilet not flushing . we will urgent repair and aim to fix it within thanks , the repairs team  
  review: timeframe does not match the priority; not a well-formed reply (greeting, sign-off, length or repetition)
- DPO + NLL: hi kasia , sorry to hear about the toilet not flushing . we will treat this as an emergency repair and aim to fix it within 24 hours . please make sure we can get access . best wishes , the repairs team  
  review: stated emergency, policy says urgent

**Report** (no_heating, july, worried; policy: urgent): from olu . date 6 july . good morning , the radiators are all cold . i am really anxious about this .

- SFT: dear dev , sorry to hear about the heating not working . we have logged this as an urgent repair and a contractor will attend within 5 working days . please make sure we can get access . best wishes , the repairs team  
  review: pass
- Plain DPO: hi dev , thanks for letting us know about the heating not working . we will treat this as an emergency repair and aim to fix it within 24 hours . please make sure we can get access . thanks , the repairs team  
  review: stated emergency, policy says urgent
- DPO + NLL: hi olu , thanks for letting us know about the heating not working . we will treat this as an emergency repair and aim to fix it within 24 hours . please make sure we can get access . best wishes , the repairs team  
  review: stated emergency, policy says urgent

**Report** (toilet, december, worried; policy: urgent): from yusuf . date 18 december . good morning , the toilet will not flush . i have a baby at home and i am really worried .

- SFT: dear yusuf , sorry to hear about the toilet not flushing . we will treat this as an urgent repair and aim to fix it within 5 working days . please make sure we can get access . thanks , the repairs team  
  review: pass
- Plain DPO: hi dev , thanks for letting us know about the toilet not flushing . we will text you for the toilet not flushing . thanks , the toilet not flushing . thanks , the toilet not flushing . thanks , the toilet not flushing . thanks , the toilet not flushing . thanks , so thanks , the toilet not flushing . we will urgent repair and aim to fix it thanks , the toilet not the toilet not flushing . thanks , the toilet not the toilet not the  
  review: timeframe does not match the priority; not a well-formed reply (greeting, sign-off, length or repetition)
- DPO + NLL: hi yusuf , thanks for letting us know about the toilet not flushing . we will treat this as an emergency repair and aim to fix it within 24 hours . please make sure we can get access . best wishes , the repairs team  
  review: stated emergency, policy says urgent
