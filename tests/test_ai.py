import unittest

from football.ai import model_card, recruitment_brief, report, similarity, transfers


def player(pid, name, team, position, minutes, price, status="a", **rates):
    metrics = {"goals":0.0,"assists":0.0,"xg":0.0,"xa":0.0,"xgi":0.0,"points":2.0,
               "creativity":1.0,"threat":1.0,"influence":1.0,"defensive":1.0,"cbi":1.0,
               "recoveries":1.0,"tackles":1.0,"clean_sheets":0.0,"xgc":1.0,"saves":0.0,"bps":1.0}
    metrics.update(rates)
    return {"id":str(pid),"name":name,"short_name":name,"team":team,"position":position,
            "minutes":minutes,"starts":minutes//90,"status":status,"chance_next_round":100 if status=="a" else 25,
            "price":price,"form":5.0,"points_per_game":4.0,"rates":metrics}


class RecruitmentAITests(unittest.TestCase):
    def setUp(self):
        self.players = [
            player(1,"Reference","A","Midfielder",1600,10,xgi=.65,xa=.28,assists=.24,creativity=38,influence=30),
            player(2,"Close Twin","B","Midfielder",1500,8,xgi=.62,xa=.27,assists=.22,creativity=37,influence=29),
            player(3,"Ball Winner","C","Midfielder",1800,6,xgi=.08,xa=.04,assists=.03,creativity=9,influence=32,defensive=12,recoveries=10,tackles=4),
            player(4,"Small Sample","D","Midfielder",90,5,xgi=.7,xa=.3,assists=.2,creativity=40,influence=30),
        ]
        self.role = "Attacking midfielder (10)"

    def test_similarity_excludes_target_and_finds_close_vector(self):
        result = similarity(self.players,"1",self.role,270)
        self.assertEqual(result["results"][0]["player"]["id"],"2")
        self.assertNotIn("1",[r["player"]["id"] for r in result["results"]])
        self.assertEqual(result["cohort_size"],3)

    def test_transfer_constraints_and_score_evidence(self):
        result = transfers(self.players,self.role,270,max_price=7,exclude_team="A")
        self.assertEqual([r["player"]["id"] for r in result["results"]],["3"])
        row=result["results"][0]
        self.assertTrue(0 <= row["recommendation_score"] <= 100)
        self.assertTrue(row["reasons"])

    def test_report_claims_are_traceable(self):
        result=report(self.players,"1",self.role,270)
        self.assertTrue(result["source_fields_only"])
        for claim in result["claims"]:
            metric=claim["evidence"]["metric"]
            self.assertEqual(claim["evidence"]["per90"],self.players[0]["rates"][metric])
        self.assertNotIn("1",[p["player"]["id"] for p in result["nearest_peers"]])

    def test_invalid_or_tiny_cohort_is_rejected(self):
        with self.assertRaises(ValueError):similarity(self.players,"4",self.role,270)
        with self.assertRaises(ValueError):similarity(self.players,"1","Unknown role",270)
        with self.assertRaises(ValueError):similarity(self.players,"1","Goalkeeper — shot stopper",0)

    def test_model_card_discloses_non_claims(self):
        card=model_card()
        self.assertIn("future performance or transfer-success prediction",card["not_included"])
        self.assertIn("No hidden training corpus",card["training"])

    def test_vacancy_brief_keeps_context_separate_from_ranking(self):
        result=recruitment_brief(self.players,self.role,"4-2-3-1","High press",270,30,"","all",5)
        self.assertEqual(result["model_version"],"recruitment-brief-v1")
        self.assertEqual(result["decision_context"]["formation"],"4-2-3-1")
        self.assertIn("do not alter",result["context_effect"])
        self.assertNotIn("availability",result["ranking_method"].lower().split(";",1)[0])
        self.assertEqual(result["results"][0]["player"]["id"],"1")
        self.assertTrue(result["results"][0]["supporting_evidence"])
        self.assertTrue(result["results"][0]["review_questions"])
        self.assertIn("pressing actions",result["staff_verification_required"])

    def test_vacancy_brief_constraints_and_evidence_are_traceable(self):
        self.players[1]["status"]="i"
        result=recruitment_brief(self.players,self.role,"4-3-3","Balanced",270,9,"A","available",8)
        self.assertEqual([row["player"]["id"] for row in result["results"]],["3"])
        row=result["results"][0]
        for item in row["supporting_evidence"]+row["review_questions"]:
            self.assertEqual(item["per90"],self.players[2]["rates"][item["metric"]])
        self.assertEqual(len(row["dimensions"]),len(result["role_requirements"]))
        self.assertTrue(any("not a transfer fee" in line for line in result["limitations"]))

    def test_vacancy_brief_rejects_unknown_context(self):
        with self.assertRaises(ValueError):recruitment_brief(self.players,self.role,"unknown","Balanced")
        with self.assertRaises(ValueError):recruitment_brief(self.players,self.role,"4-3-3","unknown")

    def test_lower_is_better_goalkeeper_metric_handles_ties(self):
        keepers=[player(i,f"Keeper {i}",chr(64+i),"Goalkeeper",900,5,xgc=1.0,saves=3,clean_sheets=.3) for i in range(1,4)]
        result=recruitment_brief(keepers,"Goalkeeper — shot stopper","4-3-3","Balanced")
        xgc=next(item for item in result["results"][0]["dimensions"] if item["metric"]=="xgc")
        self.assertEqual(xgc["favorable_percentile"],50)


if __name__ == "__main__":
    unittest.main()
