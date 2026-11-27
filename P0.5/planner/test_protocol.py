import unittest
from protocol import ProposalError, parse_reply, request_model, validate_decision

class PlannerTests(unittest.TestCase):
    def test_formats(self):
        command = 'comp01.Tile2D(L1,L2,16,32)'
        fence = chr(96)*3
        for text in ['<SCHEDULE>'+command+'</schedule>', command+'</SCHEDULE>',
                     'An idea.\n'+command+'\n</schedule>',
                     'Plan\n'+fence+'dsl\n'+command+'\n'+fence+'\nDone.', command]:
            with self.subTest(text=text):
                self.assertEqual(parse_reply(text).dsl, command)
        for text in ['<schedule>'+command, '<schedule>'+command+'</schedule><schedule>'+command+'</schedule>',
                     '<schedule>'+command+'+???</schedule>', 'example: '+command, 'text STOP text',
                     'bad()+\n'+command+'</schedule>', 'STOP\n<schedule>'+command+'</schedule>']:
            with self.subTest(text=text), self.assertRaises(ProposalError):
                parse_reply(text)
        self.assertEqual(parse_reply('<SCHEDULE>no_further_transformations</schedule>').decision,'STOP')

    def test_decisions(self):
        a = parse_reply('NEW_SKELETON\n<schedule>comp01.Unroll(L2,4)</schedule>')
        b = parse_reply('TUNE_PARAMETERS\n<schedule>comp01.Unroll(L2,8)</schedule>')
        self.assertEqual(validate_decision(b,a), 'TUNE_PARAMETERS')
        with self.assertRaises(ProposalError):
            validate_decision(b,None)
        with self.assertRaises(ProposalError):
            validate_decision(parse_reply('TUNE_PARAMETERS\ncomp01.Unroll(L1,8)'),a)
        self.assertEqual(validate_decision(parse_reply('STRUCTURAL_MUTATE\ncomp01.Reverse(L1)'),a),'STRUCTURAL_MUTATE')

    def test_retry(self):
        events = []
        def fake(payload):
            return 200, {}, {'id':'req-test','usage':{'prompt_tokens':2,'completion_tokens':3},
                             'choices':[{'finish_reason':'length','message':{'content':'STOP'}}]}
        result = request_model([], 'opt', 11, fake, events.append, lambda:len(events)+1)
        self.assertIsNone(result)
        self.assertEqual([e['request']['max_tokens'] for e in events],[512,768])
        self.assertEqual([e['finish_reason'] for e in events],['length','length'])
        self.assertEqual(events[0]['completion_tokens'],3)
        self.assertTrue(all('structured_outputs' not in e['request'] for e in events))

if __name__ == '__main__':
    unittest.main()

