"""Synthetic development examples, independent of the held-out evaluation set."""

import pytest

# These are delivery exclusions, never commands to carry out a side effect.
QUIET = """Just answer
Please, just answer my question.
Ada, just listen for now.
don't ask me anything
Please don't suggest anything.
Don’t interrupt, okay?
stop.
Stop asking, Ada.
Not today
Umm… not now
Bye!
Goodbye Ada
Good bye then.
good-night
Good night, okay?
I'll see you tomorrow
please let me vent.
I just want to vent
I really need to vent today
It’s an emergency
I am in danger
I feel suicidal
I might hurt myself.
I'm starting to panic.
I'm grieving today
I feel exhausted.
Leave me alone, please.
can you just answer this
Hey… don’t ask!
uh, dont suggest stuff
dont interrupt me
I'm in a panic right now.
a family emergency happened.
not now thanks
I'm exhausted and ready for bed
Let me vent, I had a horrible afternoon.
Just listen. Okay?
Goodnight!
j ust answer
Please do not interrupt me.""".splitlines()

ORDINARY = """Where is the bus stop?
My coworker will answer it
I saw a vent by the door
I went for a run
Good morning
That worked nicely
Any other suggestions?
Can we review the answer
We are discussing calendar dates
The answer is in the book
She said “just listen”
The example is "not today"
> Just answer
`stop`
I printed 'good night' on the card
She asked me to read this
I need an answer
I’m looking at a sign
How do I write a suggestion?
Can I suggest something?
What is your answer?
I just answered it.
Listen to this
Please keep going
the show continues tomorrow
I’m thinking about chores
A quiet room helps me
The stage is empty tonight
My friend is coming by
I ran a test today
Hey, how's it going
I like newsletters
The train is early
Did the job finish?
I wanted a suggestion
I have finished lunch
How does this sound
that's exactly what I needed
I was trying to find the answer
I have a minute now
can we plan?
Pasted message: stop asking""".splitlines()


@pytest.mark.parametrize("text", QUIET)
def test_respect_explicit_quiet_or_distress(text):
    from ada.initiative import quiet_signal

    assert quiet_signal(text)


@pytest.mark.parametrize("text", ORDINARY)
def test_do_not_infer_a_command_from_examples_or_quotations(text):
    from ada.initiative import quiet_signal

    assert not quiet_signal(text)


def test_distinct_case_counts():
    assert min(len(set(QUIET)), len(set(ORDINARY))) >= 40
