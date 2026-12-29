"""Long-form copy for the service pages.

Each entry adds three things to the matching SERVICES entry in views.py:
  facts    - (label, answer) pairs shown in the "At a Glance" box
  sections - h2 sections shown under the cards
  faqs     - extra questions, appended to the ones in SERVICES

Rules for this copy: write to the customer, only state what the business
actually does, and give each page its own information. Prices must match
/pricing/.
"""


def p(text):
    return {'p': text}


def ul(*items):
    return {'ul': list(items)}


def table(head, *rows):
    return {'head': list(head), 'rows': [list(r) for r in rows]}


def sec(title, *blocks):
    return {'title': title, 'blocks': list(blocks)}


def q(question, answer):
    return {'q': question, 'a': answer}


LOAD_TABLE = table(
    ('Load size', 'Price', 'Sumner & Robertson County (10% off)'),
    ('Single item or minimum, up to 2 cubic yards', '$150', '$135'),
    ('1/4 trailer, 5 cubic yards', '$265', '$238.50'),
    ('1/2 trailer, 10 cubic yards', '$475', '$427.50'),
    ('3/4 trailer, 15 cubic yards', '$675', '$607.50'),
    ('Full trailer, 20 cubic yards', '$875', '$787.50'),
)


SERVICE_CONTENT = {

    'junk-removal': {
        'facts': [
            ('Price', '$150 minimum, $875 for a full 20 cubic yard trailer'),
            ('How it is priced', 'By volume. You only pay for the space you fill.'),
            ('Scheduling', 'Next-day is usually open. Same-day when we have room.'),
            ('Included', 'Labor, loading, hauling, landfill fees, and sweep-up'),
        ],
        'sections': [
            sec('How Much Does Junk Removal Cost?',
                p('Our junk removal prices are based on how much of our 20 cubic yard dump trailer your items fill. The price is prorated, so a load that lands between two sizes is priced between them. Labor, landfill fees, taxes, and transport are already included.'),
                LOAD_TABLE,
                p('For a sense of scale, a full trailer holds about 6 to 8 pickup truck loads. A single couch or a washer usually falls under the $150 minimum. A few items cost extra because landfills charge more for them: mattresses and box springs are $50 each when added to a load, and tires start at $15. For example, a quarter trailer with one mattress comes to $315.')),
            sec('What Happens on Pickup Day',
                p('We call before we arrive. When we get there, you show us what is going and we give you a firm price before we touch anything. If you are happy with it, we start loading right away.'),
                ul('<strong>You point, we carry.</strong> We go up stairs, into basements, and out to the back fence. Nothing has to be moved to the curb.',
                   '<strong>We take things apart when needed.</strong> Bed frames, sectionals, desks, and swing sets often have to come apart to fit through a door or gate.',
                   '<strong>We clean up behind ourselves.</strong> The area gets swept before we leave.',
                   '<strong>You pay when it is done.</strong> We take cash, checks, and all major credit and debit cards.')),
            sec('Furniture Removal and Appliance Pickup',
                p('Old furniture is the most common reason people call. Many donation centers turn away couches with stains, tears, or pet damage, and most city trash trucks will not take them either. We haul sofas, sleeper sofas, recliners, dressers, dining sets, entertainment centers, and mattresses in any condition.'),
                p('We also pick up washers, dryers, stoves, dishwashers, water heaters, and microwaves. Refrigerators, freezers, and window AC units contain refrigerant, which has to be removed by a certified technician before we can haul them. Ask us about it when you call.')),
            sec('Junk Removal for Homes, Rentals, and Businesses',
                p('Homeowners call us before a move, after a remodel, or when the spare room has finally filled up. Landlords call when a tenant leaves things behind. Businesses call for old desks, shelving, pallets, and the pile behind the building.'),
                p('Some jobs need more than a pickup. If yours is bigger, these pages explain how we handle it: <a href="/garage-clean-out/">garage and basement cleanouts</a>, <a href="/estate-clean-out/">estate cleanouts</a>, <a href="/eviction-clean-out/">eviction cleanouts</a>, <a href="/storage-unit-clean-out/">storage units</a>, and <a href="/light-demolition/">demolition</a>.')),
            sec('Where Your Junk Goes',
                p('Not everything belongs in a landfill. Usable furniture and household goods can go to local donation centers, metal goes to recycling, and clean cardboard gets recycled too. What is left goes to a permitted disposal site. If you have copper, brass, or aluminum, we may even be able to <a href="/scrap-metal-pickup/">buy it from you</a>.')),
            sec('Do You Need a Dumpster or Junk Removal?',
                p('A dumpster makes sense if you are doing the work yourself over a week or more and have a place to put it. Junk removal makes sense when you want it gone in one visit, do not want to do the lifting, or have no room for a dumpster in the driveway. We do not rent dumpsters. We bring the trailer, fill it, and take it with us the same day.')),
        ],
        'faqs': [
            q('Do I have to be home for the pickup?', 'Not always. If the items are outside or you can give us access, send us photos for an estimate. When we arrive, we send you the final price and start once you approve it.'),
            q('Do you haul paint, motor oil, or items with bed bugs?', 'Yes. We take paint, used motor oil, tires, and furniture or mattresses with bed bugs. Bed bug items cost more because of the extra handling, so tell us about them when you call.'),
            q('Is a photo estimate the same as a quote?', 'No. Photos are the fastest way to get an estimate. Your quote comes from an in-person walk-through, where we can see everything that is going.'),
            q('Will you take just one item?', 'Yes. A single couch, mattress, or appliance is a $150 minimum pickup, or $135 in Sumner and Robertson Counties.'),
            q('Do you take tires?', 'Yes. Tires are $15 each without a rim and $18 with a rim. Tractor tires are $50 and specialty tires are $125.'),
        ],
    },

    'fence-removal': {
        'facts': [
            ('We remove', 'Wood, chain-link, metal, and vinyl fences'),
            ('Posts', 'Pulled, or cut flush if set in concrete'),
            ('Price', 'Free estimate from photos or a visit'),
            ('Haul-away', 'Included. Nothing is left on your lawn.'),
        ],
        'sections': [
            sec('What Affects the Cost of Fence Removal',
                p('Two fences of the same length can be very different jobs. When we price yours, this is what we look at:'),
                ul('<strong>Length and height.</strong> A six-foot privacy fence fills a trailer much faster than four-foot chain-link.',
                   '<strong>Material.</strong> Wood is bulky. Chain-link rolls up tightly but has steel posts and top rail to cut.',
                   '<strong>Posts.</strong> Posts set in dirt usually pull. Posts set in concrete take longer, and the concrete is heavy to haul.',
                   '<strong>Access.</strong> If we can back the trailer close to the fence line, the job goes faster than a long carry from the back yard.',
                   '<strong>Growth.</strong> Vines, brush, and small trees woven through the fence have to be cut out first.'),
                p('The quickest way to get an estimate is to send a few photos and a rough length. Pacing it off is close enough.')),
            sec('Wood Fence Removal',
                p('Wood privacy fences usually fail at the posts first, then the rails sag and the pickets come loose. We take the panels down in sections, pull or cut the posts, and pick up the loose boards. Old fence wood is full of nails and staples, so we do not leave scraps in the grass.')),
            sec('Chain-Link and Metal Fence Removal',
                p('For chain-link, we cut the ties, roll up the fabric, and remove the top rail, gates, and posts. Metal goes to recycling when possible. If your chain-link has grown into the tree line, we can clear enough brush to get it out.')),
            sec('Should You Pull the Posts or Cut Them Flush?',
                p('If a new fence is going in the same line, ask your installer. Many want the old posts and concrete out so the new posts can go in the same spacing. If you are leaving the yard open, cutting posts flush with the ground costs less and leaves no holes to fill. Either way, we need to know before we quote.')),
            sec('Before We Arrive',
                ul('Confirm the fence is yours. If it is on a shared line, talk with your neighbor first.',
                   'Check with your HOA if you have one.',
                   'If posts are being dug out, have underground utilities marked. Calling 811 is free.',
                   'Plan for pets. Your yard will be open once the fence is down.',
                   'Move planters, toys, and furniture a few feet away from the fence.')),
            sec('Other Work We Can Do on the Same Visit',
                p('Fence jobs often go along with an old <a href="/light-demolition/">shed or deck</a> that needs to come down, or a pile of <a href="/junk-removal/">junk along the back of the lot</a>. Doing it all in one trip is usually cheaper than booking two.')),
        ],
        'faqs': [
            q('Can you remove only part of a fence?', 'Yes. We can take out one side, a storm-damaged section, or a few panels and leave the rest standing.'),
            q('Do you install new fences?', 'No. We take the old one down and haul it away so your fence installer can start with a clear line.'),
            q('How long does it take to remove a fence?', 'It depends on the length, the posts, and how overgrown the fence is. We will tell you how long to expect when we give you the price.'),
        ],
    },

    'estate-clean-out': {
        'facts': [
            ('Price', 'Free in-person walk-through. Full homes can run $2,000 or more.'),
            ('Typical size', '40 to 60 or more cubic yards for a full house'),
            ('Time on site', '1 to 2 days for most single-family homes'),
            ('You decide', 'What to keep, donate, sell, or have appraised'),
        ],
        'sections': [
            sec('How Much Does an Estate Cleanout Cost?',
                p('A full estate cleanout can run $2,000 or more. That is because a whole house often holds 40 to 60 cubic yards or more, which is two to three full trailers. Smaller jobs, such as one or two rooms, cost less and are priced by the load on our <a href="/pricing/">pricing page</a>.'),
                p('We price estates in person because photos miss too much. During the free walk-through we look at:'),
                ul('How many rooms, closets, and outbuildings need to be emptied',
                   'Stairs, narrow halls, and how close we can park the trailer',
                   'Heavy pieces such as pianos, safes, gun cabinets, and workshop tools',
                   'What the family is keeping, donating, or selling first',
                   'Your deadline, such as a closing date or the end of a lease')),
            sec('Where to Start When You Inherit a House Full of Belongings',
                p('If you are the one handling the estate, you do not have to figure out every item before you call. These steps make it easier:'),
                ul('<strong>Confirm who can make decisions.</strong> If the estate is in probate, the executor or administrator should approve the cleanout before anything leaves.',
                   '<strong>Find the paperwork first.</strong> Look for wills, deeds, titles, insurance policies, tax records, and military papers. Check desks, filing cabinets, nightstands, and coat pockets.',
                   '<strong>Let family choose.</strong> Set a date for relatives to pick up what they want.',
                   '<strong>Sell before you clear.</strong> If you are having an estate sale or appraisal, do it first. We handle what is left.',
                   '<strong>Leave the rest to us.</strong> You do not need to bag, box, or carry anything.')),
            sec('What We Remove From an Estate',
                p('We clear bedrooms, kitchens, bathrooms, attics, basements, garages, sheds, and yards. That includes furniture, clothing, dishes, books, linens, appliances, tools, holiday decorations, and the contents of the pantry. Refrigerators and freezers need the refrigerant removed by a certified technician first.'),
                p('We also take old paint and motor oil, which most estates have in the garage or basement. We cannot haul gasoline, pesticides, pool chemicals, propane tanks, car batteries, or asbestos. If we find any, we will point them out and tell you where they can go.')),
            sec('Estate Cleanouts From Out of Town',
                p('Many of the people who call us live in another state. You can meet us at the house for the walk-through, or have a relative, neighbor, attorney, or realtor let us in. We send photos before and after, call if we find something that looks important, and let you know when the house is empty.')),
            sec('Working With Realtors, Executors, and Attorneys',
                p('We schedule around showings, inspections, and court dates. If the home needs more than hauling before it can be listed, we can also handle <a href="/move-in-move-out-cleaning/">cleaning after the cleanout</a> and tear out <a href="/light-demolition/">worn flooring, cabinets, or old sheds</a>.')),
            sec('A Recent Estate Job',
                p('One home had a packed garage, a full kitchen, heavy urine damage, and roaches. We emptied every room, pulled the appliances out, and cleaned behind them. The garage went from wall-to-wall boxes to a clear floor. Photos from that job are below. If the home you are dealing with is in rough shape, it will not surprise us.')),
        ],
        'faqs': [
            q('Do I need to clean or sort anything before you come?', 'No. Take what you want to keep and leave everything else where it is. We do the sorting, carrying, and loading.'),
            q('Can you clear just part of the house?', 'Yes. We can do a single room, the attic, the garage, or an outbuilding. Smaller loads are priced by volume, starting at $150.'),
            q('What if you find money, jewelry, or documents?', 'We stop and set them aside for you. Tell us ahead of time if there is something specific you are looking for.'),
        ],
    },

    'eviction-clean-out': {
        'facts': [
            ('Who we help', 'Landlords, property managers, and investors'),
            ('Scheduling', 'Next-day is common. Same-day when available.'),
            ('Price', 'By volume, $150 to $875 per trailer load'),
            ('Records', 'Before and after photos on request'),
        ],
        'sections': [
            sec('What an Eviction Cleanout Costs',
                p('You pay for the space the load takes up. A few leftover items may only be the $150 minimum. A full 20 cubic yard trailer is $875, and a packed house or a unit with a full yard can take more than one. In Sumner and Robertson Counties, load prices are 10% lower.'),
                p('Mattresses and box springs are $50 each when added to a load, and evictions usually have a few. We count them when we quote so the total does not change later. See all of our <a href="/pricing/">load sizes and prices</a>.')),
            sec('When to Call Us',
                p('Call as soon as you know the date you will get the property back. We can pencil in the job and confirm it once you have possession. We only remove belongings after you have the legal right to have them removed, so check with your attorney or the court if you are unsure how long a tenant\'s property has to be held.'),
                p('Have the locks changed before we arrive if you can. It keeps the unit secure during the cleanout and stops anyone from going back in for items.')),
            sec('What We Find in Eviction Units',
                p('Every one is different, but most have some mix of the following:'),
                ul('Furniture, mattresses, and appliances left in every room',
                   'Bagged and loose trash, food, and full cabinets',
                   'Belongings moved out to the yard, porch, or driveway',
                   'Damaged flooring, broken cabinets, or holes in the drywall',
                   'Items in a shed, garage, or crawl space that nobody mentioned')),
            sec('From Full to Ready for Repairs',
                p('On one recent eviction, belongings covered the front yard, side yard, back yard, and driveway, and the house was still full inside. After we hauled it away, the owner also had us tear out the kitchen. The photos are below.'),
                p('Having one crew for all of it saves you days between contractors. We can clear the unit, <a href="/light-demolition/">remove damaged cabinets and flooring</a>, and then do the <a href="/move-in-move-out-cleaning/">move-out cleaning</a> so it can be shown again.')),
            sec('Photos and Paperwork for Your File',
                p('Tell us before we start if you want documentation. We can take photos of each room before and after and give you a written summary of what was removed. Owners use these for security deposit questions, insurance, and their own records. Property managers can have the invoice sent straight to the office.')),
            sec('Apartments, Houses, and Mobile Homes',
                p('We clear all three. For apartments, let us know the floor, whether there is an elevator, and any rules about where we can park. For houses and mobile homes, tell us about sheds and outbuildings so we bring enough trailer space the first time.')),
        ],
        'faqs': [
            q('Do I need to be there during the cleanout?', 'No. You can meet us to unlock the unit, use a lockbox, or have your on-site manager let us in. We will send photos when it is finished.'),
            q('Will you remove a tenant while you are there?', 'No. We only clear out belongings after the eviction is complete and you have possession of the property.'),
            q('Can you clear several units at once?', 'Yes. Send us the addresses and we will schedule them together. See our property manager services page for ongoing work.'),
        ],
    },

    'foreclosure-clean-out': {
        'facts': [
            ('Who we help', 'REO agents, asset managers, banks, and investors'),
            ('Photos', 'Before and after, on every foreclosure job'),
            ('Price', 'By volume, after we walk the property'),
            ('Also available', 'Tear-outs, shed removal, and cleaning'),
        ],
        'sections': [
            sec('Foreclosure Cleanout Services, Start to Finish',
                ul('<strong>Send the address and access details.</strong> A lockbox code, the listing agent\'s number, or a time to meet all work.',
                   '<strong>We walk the property.</strong> We check every room, the attic, the crawl space, the garage, and the yard, and take photos.',
                   '<strong>You approve the price.</strong> It covers labor, hauling, and landfill fees.',
                   '<strong>We clear it.</strong> Everything you listed for removal goes in one job, not a series of small trips.',
                   '<strong>You get the after photos.</strong> We can also provide a list of what was removed.')),
            sec('What Does a Foreclosure Cleanout Cost?',
                p('Our loads run from $150 for a minimum pickup to $875 for a full 20 cubic yard trailer. A lightly furnished house may be one load. A house that was full when the owner left, with a loaded garage and a yard, can be several.'),
                p('Foreclosures also tend to have heavier material than other cleanouts, like leftover lumber, tile, shingles, and old appliances. Heavy construction debris fills a trailer by weight first, so it is priced at $875 for up to 10 cubic yards and $150 for each yard after that. We will tell you which rate applies before we start.')),
            sec('Common Problems in Bank-Owned Homes',
                p('Vacant houses do not hold up well. By the time we are called, the power may be off, the grass is high, and people may have dumped trash on the lot. We bring our own lights and tools, and we plan for homes without running water or electricity.'),
                p('Some things need a specialist first. We do not remove mold, asbestos, or chemicals. If we see any of these on the walk-through, we will show you where they are so you can bring in a licensed company. We can clear everything else before or after they come.'),
                p('Animal waste, urine-soaked flooring, and bed bugs are things we do handle. They cost more than a standard trash-out because of the extra protection, disposal, and sanitizing, and we include that in the quote.')),
            sec('Getting the House Ready to List',
                p('Buyers and appraisers notice the inside and the outside. Along with the trash-out, we can haul off brush and yard debris, take down a <a href="/light-demolition/">collapsing shed or deck</a>, remove a <a href="/fence-removal/">broken fence</a>, pull up ruined carpet, and do a <a href="/move-in-move-out-cleaning/">final cleaning</a> once the house is empty.')),
            sec('Foreclosure, Eviction, or Estate: Which Service Do You Need?',
                p('If a bank or investor owns the home and it is vacant, you are in the right place. If you are a landlord getting a rental back from a tenant, see our <a href="/eviction-clean-out/">eviction cleanout</a> page. If you inherited the home or are settling an estate, our <a href="/estate-clean-out/">estate cleanout</a> page explains how we handle family belongings.')),
        ],
        'faqs': [
            q('How soon can you start on a foreclosure?', 'Often within a day or two of getting access. Call 615-881-2505 with the address and your deadline.'),
            q('What if there is no power or water at the house?', 'That is common and we plan for it. Let us know ahead of time so we bring lights.'),
            q('Do you handle the yard as well?', 'We haul away brush, dumped trash, and debris. We do not provide ongoing lawn care.'),
        ],
    },

    'bulk-cardboard-removal': {
        'facts': [
            ('Price', '$150 minimum, then by volume'),
            ('Schedule', 'One time, weekly, every other week, or monthly'),
            ('Who calls us', 'Stores, warehouses, offices, and new homeowners'),
            ('Where it goes', 'Recycled when it is clean and dry'),
        ],
        'sections': [
            sec('Cardboard Box Removal for Homes',
                p('A move or a houseful of new furniture can leave you with more boxes than your recycling bin will hold in two months. Breaking them down, tying them up, and feeding them to the bin a few at a time gets old fast. We take the whole pile at once, along with the foam, plastic wrap, and packing paper.'),
                p('If you just built out a new home, we can also take the old furniture you replaced, so you only need one <a href="/junk-removal/">pickup</a>.')),
            sec('Commercial Cardboard Pickup for Businesses',
                p('For a business, cardboard is a space and safety problem. It blocks stockroom aisles, fills the dumpster you pay to have emptied, and sits near loading doors where it can get wet or catch fire. We work with:'),
                ul('Retail stores during resets, remodels, and holiday deliveries',
                   'Warehouses and online sellers with steady inbound freight',
                   'Offices that just received desks, chairs, or computers',
                   'Restaurants and event spaces after a large delivery',
                   'Apartment communities where boxes pile up around the dumpsters')),
            sec('How Much Does Cardboard Removal Cost?',
                p('It is priced by how much space it takes in our trailer, starting at $150 for up to 2 cubic yards. A half trailer is $475 and a full 20 cubic yard trailer is $875. The easiest way to lower your price is to flatten the boxes. A stack of flat cardboard takes up a small fraction of the space of the same boxes left whole.')),
            sec('One-Time Haul or Regular Pickup?',
                p('A one-time haul fits a move, a store opening, or a pile that has gotten away from you. If your dumpster is overflowing with cardboard every week, a set schedule is usually easier. We agree on a day, a pickup spot, and a price based on your normal volume, and adjust if your busy season changes it.')),
            sec('What Can and Cannot Be Recycled',
                p('Clean, dry cardboard is one of the easiest materials to recycle. Tape and labels are fine. These usually are not:'),
                ul('Cardboard soaked by rain or stored on a wet floor',
                   'Boxes with grease or food on them',
                   'Waxed boxes, such as some produce and seafood cartons'),
                p('We can still haul those away. They just go to disposal instead of recycling. Keeping your pile under a roof makes a difference.')),
        ],
        'faqs': [
            q('How much cardboard is too much for you?', 'We have not found the limit. For very large amounts, we schedule more than one trailer load.'),
            q('Can you pick up after hours?', 'No. Disposal sites close in the afternoon, so we pick up during the day. Tell us your store or dock hours and we will find a time that stays out of the way of customers and deliveries.'),
            q('Do you provide a dumpster or container for cardboard?', 'No. We do not rent dumpsters or containers. We come to you, load the cardboard, and take it with us.'),
        ],
    },

    'garage-clean-out': {
        'facts': [
            ('Price', '$150 to $875 per trailer load, by volume'),
            ('Time on site', '2 to 4 hours for most two-car garages'),
            ('Included', 'Sorting, carrying, loading, hauling, and sweeping'),
            ('Good to know', 'We can take down shelves and workbenches too'),
        ],
        'sections': [
            sec('How Much Does a Garage Cleanout Cost?',
                p('It depends on how much is leaving, not how big the garage is. If you are clearing one wall, a quarter trailer may cover it. A garage you cannot walk through can fill a whole trailer or more. These are our load prices, and anything in between is prorated:'),
                LOAD_TABLE,
                p('Send a few photos from the doorway and we can usually give you a good idea of the size before we come out.')),
            sec('What We Take From Garages and Basements',
                ul('Old furniture, mattresses, and carpet rolls',
                   'Shelving, cabinets, pegboard, and workbenches',
                   'Bikes, exercise machines, and sports gear',
                   'Lawn mowers, grills, and yard tools with the fuel drained',
                   'Holiday decorations, toys, and boxes from past moves',
                   'Leftover lumber, tile, and drywall from old projects',
                   'Tires, starting at $15 each',
                   'Water-damaged boxes and belongings'),
                p('We take old paint and used motor oil too. We cannot take gasoline, pesticides, pool chemicals, propane tanks, or car batteries. Set them to one side and we can tell you how to get rid of them. Most counties hold household hazardous waste days during the year.')),
            sec('Basement Cleanouts',
                p('Basements bring two extra problems: stairs and moisture. We carry everything up, so you do not have to worry about a sleeper sofa or a chest freezer on a narrow staircase. If boxes and carpet have been sitting on a damp floor, get them out soon, because they hold moisture against the walls and slab.'),
                p('Turning the basement into living space, or taking it back to the studs? Our crew also does <a href="/light-demolition/">basement demolition</a>, including drywall, flooring, and old cabinets.')),
            sec('How to Get Ready for a Garage Cleanout',
                p('You do not have to do any of this, but a little time beforehand can lower your cost and help us move faster:'),
                ul('Pull out what you are keeping, or mark it with painter\'s tape.',
                   'Check boxes for photos, tools, and paperwork before they go.',
                   'Move your car so we can back the trailer close to the door.',
                   'Decide if anything should be donated so we can load it separately.')),
            sec('When the Garage Is Really Packed',
                p('We have cleared garages stacked wall to wall and up to the ceiling. Some of those photos are on this page. If yours is part of a bigger situation in the home, our <a href="/estate-hoarder-cleanout/">hoarder cleanout</a> page explains how we work through a full house with patience and without judgment. If the garage belongs to a parent or relative who has passed, start with <a href="/estate-clean-out/">estate cleanouts</a>.')),
        ],
        'faqs': [
            q('Do I need to sort everything before you arrive?', 'No. If you know what is staying, mark it or move it. If you do not, walk through it with us and point as we go.'),
            q('Can you clean out an attic or shed at the same time?', 'Yes. Attics, sheds, and carports can be part of the same visit. It all counts toward the same load.'),
            q('Do you organize garages or install shelving?', 'No. We clear out what you do not want and sweep up, so you or an organizer can start with an empty space.'),
        ],
    },

    'storage-unit-clean-out': {
        'facts': [
            ('Price', '$150 to $475 for most units'),
            ('Time on site', '1 to 3 hours'),
            ('Scheduling', 'Same-day and next-day often available'),
            ('Left behind', 'An empty, swept unit you can turn in'),
        ],
        'sections': [
            sec('How Much Does a Storage Unit Cleanout Cost?',
                p('Most storage unit cleanouts cost $150 to $475. The price depends on how much is in the unit, not the size on your lease. A large unit that is half empty can cost less than a small one packed to the ceiling. This table shows the most each size could hold if it were filled to an 8-foot ceiling:'),
                table(('Unit size', 'If packed to the ceiling', 'What people usually keep there'),
                      ('5 x 5', 'About 7 cubic yards', 'Boxes, seasonal items, a few small pieces'),
                      ('5 x 10', 'About 15 cubic yards', 'One bedroom of furniture and boxes'),
                      ('10 x 10', 'About 30 cubic yards', 'A small apartment'),
                      ('10 x 20', 'About 59 cubic yards', 'A house, or furniture plus a vehicle')),
                p('Few units are filled that tightly. For comparison, our half trailer is 10 cubic yards for $475 and a full trailer is 20 cubic yards for $875. A big unit that really is full to the ceiling can cost more than the usual range, and we will tell you that up front.')),
            sec('Is It Time to Let the Unit Go?',
                p('Add up what you have paid in rent since you last opened the door. If it is more than the contents are worth, clearing it out is the cheaper choice. People call us most often when:'),
                ul('The rent went up and they no longer remember what is in there',
                   'They are settling a parent\'s or spouse\'s belongings',
                   'A move, divorce, or downsizing is finished and the leftovers are not needed',
                   'They live out of town and cannot make the trip to empty it',
                   'The facility gave them a move-out date')),
            sec('How a Storage Unit Cleanout Works',
                ul('<strong>Tell us the size and how full it is.</strong> A photo with the door open is best. We can usually give you an estimate over the phone.',
                   '<strong>Check the facility rules.</strong> We need the gate code, the unit number, and the hours. Some facilities also want to know a hauler is coming.',
                   '<strong>Unlock the unit.</strong> Meet us there and point out what you are keeping. You do not have to stay.',
                   '<strong>We empty and sweep it.</strong> We call you when it is done so you can take your lock and close the account.'),
                p('Try to schedule a few days before your next billing date. Many facilities do not prorate the last month.')),
            sec('For Storage Facility Owners and Managers',
                p('Abandoned and delinquent units cost you rent every month they sit. Once your lien process is complete and the contents can legally be removed, we clear the unit, sweep it, and haul everything away. If you have several, we can do them in one visit. We also remove furniture and mattresses dumped around the property.')),
            sec('What to Look for Before We Haul It Away',
                p('Units that have been closed for years often hold things people forgot. Before you let it all go, check for photos, birth certificates, tax records, titles, jewelry boxes, tools, and small electronics. If you cannot be there, tell us what matters and we will set it aside when we see it. If there is copper, brass, or aluminum in the unit, ask about our <a href="/scrap-metal-pickup/">scrap metal buying</a>.')),
        ],
        'faqs': [
            q('Can you clear a storage unit if I live out of state?', 'Yes. You can send the gate code and have the facility or a friend open the unit. We will send photos before and after.'),
            q('Can you move my things to a new unit or home?', 'We are not a moving company. If you are keeping a few pieces, arrange those first and we will clear the rest.'),
            q('Do you buy the contents of storage units?', 'No, but we do buy scrap copper, brass, and aluminum. Ask us about it when you call.'),
        ],
    },

    'hot-tub-removal': {
        'facts': [
            ('Price', '$350 to $600 for a standard hot tub'),
            ('Included', 'Draining, cutting, loading, hauling, and cleanup'),
            ('Before we come', 'Power must be disconnected'),
            ('Access', 'A 36-inch gate is ideal'),
        ],
        'sections': [
            sec('How Much Does Hot Tub Removal Cost?',
                p('Most standard hot tub removals cost $350 to $600. That covers draining the tub, cutting it up, loading it, hauling it away, and disposal. Where yours lands in that range depends on a few things:'),
                ul('<strong>Size.</strong> A two-person tub is a much smaller job than an eight-person tub. Swim spas are larger still and can cost more than $600.',
                   '<strong>Location.</strong> A tub on a ground-level patio is easiest. One on an upper deck, in a basement, or down a hill takes more labor.',
                   '<strong>Access.</strong> If we can park the trailer nearby, it goes quickly. A long carry through a side yard takes longer.',
                   '<strong>What is around it.</strong> We also remove decks, steps, gazebos, and concrete pads. These add to the job, so the total can go above $600.')),
            sec('Why Hot Tubs Are So Hard to Move',
                p('Even empty, a hot tub can weigh several hundred pounds, and it is usually too wide for a standard gate when it is sitting flat. The shell is acrylic or fiberglass bonded to foam, wrapped around a wood or metal frame with a pump, heater, and plumbing inside. Moving one whole takes a crew, dollies, and sometimes a crane.'),
                p('We skip that by cutting it apart where it sits. Reciprocating saws take the shell and frame down to pieces two people can carry through a gate or doorway.')),
            sec('What to Do Before We Arrive',
                ul('<strong>Have the power disconnected.</strong> Most hot tubs are hardwired to a 240-volt circuit. A licensed electrician should disconnect and cap it. If yours simply plugs in, turn it off at the breaker and unplug it. We do not do electrical work.',
                   '<strong>Drain it if you can.</strong> A garden hose on the drain valve works, but it can take a few hours. If you cannot, we will handle it. Tell us when you book.',
                   '<strong>Clear a path.</strong> Move furniture, grills, and planters away from the tub and the gate.',
                   '<strong>Keep kids and pets inside</strong> while we are cutting.')),
            sec('Hot Tub, Jacuzzi, and Spa Removal',
                p('It does not matter what brand it is or whether it still works. We remove:'),
                ul('Acrylic and fiberglass hot tubs and Jacuzzis',
                   'Hard plastic, plug-in spas',
                   'Wooden soaking tubs',
                   'Swim spas, priced by size',
                   'Hot tubs sunk into a deck')),
            sec('Selling, Donating, or Hauling It Away',
                p('If your hot tub is only a few years old and heats up, you may be able to sell it or give it away. The buyer will still need a way to move it. Once the shell is cracked, the pump is dead, or it has sat empty through a winter, it is rarely worth repairing and few people will take it for free. That is when it makes sense to have it cut up and removed.')),
            sec('What Is Left When We Are Done',
                p('We pick up the foam, plastic, and wood scraps and leave you with the bare pad or deck. If you want the whole area opened up, our <a href="/light-demolition/">demolition crew</a> can take out the deck, steps, or enclosure, and we can haul off <a href="/junk-removal/">other yard junk</a> on the same trip.')),
        ],
        'faqs': [
            q('How long does it take to remove a hot tub?', 'Many are finished in a few hours. Tubs on upper decks, inside enclosures, or with difficult access take longer.'),
            q('Do you remove hot tubs that do not work?', 'Yes. We remove them in any condition, including cracked, leaking, or full of leaves and old water.'),
            q('Can you remove the concrete pad under the hot tub?', 'Yes. Breaking up and hauling concrete is extra work, so the total can be more than the usual $350 to $600. Send us a photo with the size of the pad and we will include it in your estimate.'),
        ],
    },

    'move-in-move-out-cleaning': {
        'facts': [
            ('Best for', 'Empty homes between occupants'),
            ('Who calls us', 'Renters, sellers, landlords, and property managers'),
            ('Price', 'Free estimate by size and condition'),
            ('Also available', 'Hauling away anything left behind'),
        ],
        'sections': [
            sec('Our Move-Out Cleaning Checklist',
                p('We clean every major room from ceiling to floor, including the baseboards, the inside of the windows, the oven, and the refrigerator. This is what we work through in an empty home. If something on the list matters most to you or your landlord, tell us and we will start there.'),
                table(('Area', 'What we clean'),
                      ('Kitchen', 'Counters, sink, faucet, backsplash, cabinet fronts and shelves, stovetop, oven, microwave, refrigerator, and dishwasher front'),
                      ('Bathrooms', 'Tub, shower, tile, toilet, sink, vanity, mirrors, and fixtures'),
                      ('Bedrooms and living areas', 'Ceilings, walls, baseboards, doors, interior windows and sills, light switches, and closet shelves'),
                      ('Floors', 'Carpet vacuumed. Tile, vinyl, and hardwood swept and mopped.'),
                      ('Laundry', 'Around and behind the washer and dryer spaces, shelves, and floor'))),
            sec('Move-Out Cleaning for Renters',
                p('Most leases ask you to leave the home as clean as you found it, minus normal wear. Read yours before you book, because some name specific things, like the oven or carpets. Schedule the cleaning after your furniture is out and before you turn in the keys, then take photos of each room once it is done.'),
                p('We cannot promise that a landlord will return a deposit. A clean, empty unit with photos does give you a much better case.')),
            sec('Move-Out Cleaning for Landlords and Property Managers',
                p('Between tenants, the order of work matters. Clear the unit first, make repairs, and clean last so dust from the repairs does not undo it. We can cover the first and last steps, and the <a href="/light-demolition/">tear-out</a> in between if cabinets or flooring need to go. See <a href="/property-manager-hub/">property manager services</a> for ongoing work, or <a href="/eviction-clean-out/">eviction cleanouts</a> if the unit was left full.')),
            sec('Move-In Cleaning',
                p('Even a home that looks clean has someone else\'s dust in the closets and crumbs in the drawers. The best time to clean is after closing and before the moving truck comes, while every shelf and floor is open. If the sellers left things behind, we can haul them off on the same visit.')),
            sec('What Affects the Price',
                ul('Square footage and the number of bathrooms',
                   'How long it has been since the last thorough cleaning',
                   'Pets, smoke, or heavy grease in the kitchen',
                   'Whether the home is empty',
                   'Appliances that need to be pulled out and cleaned behind'),
                p('Photos of the kitchen, the bathrooms, and any problem areas are usually enough for us to give you an estimate.')),
            sec('Cleaning a Home in Rough Condition',
                p('Some homes need more than a wipe-down. We have cleaned houses with roaches, heavy pet damage, and years of buildup behind the appliances, and some of those photos are on this page. We are honest about what cleaning can fix. Deep stains and odors in carpet or subfloor may mean the material has to come out, and we can <a href="/light-demolition/">remove it</a>. We do not treat for pests or remove mold.')),
            sec('Deep Cleaning and Sanitizing After Animal Waste',
                p('Homes with animal feces and urine need a different kind of cleaning. We haul out the contaminated items, pull up flooring that cannot be saved, and then deep clean and sanitize the rooms. It takes more time, protection, and supplies, so it costs more than a standard move-out cleaning. We price it after seeing the home in person.')),
        ],
        'faqs': [
            q('When should I schedule a move-out cleaning?', 'After your belongings and furniture are out, and at least a day before your walk-through or key return in case something needs a second look.'),
            q('Do you clean inside the oven and refrigerator?', 'Yes. Please have the refrigerator emptied before we arrive, or let us know if you want us to throw away the food.'),
            q('Do you shampoo carpets or wash exterior windows?', 'No. We vacuum carpets and clean the inside of the windows. If you need carpets shampooed, book that after our cleaning.'),
        ],
    },

    'estate-hoarder-cleanout': {
        'facts': [
            ('Price', 'Free in-person walk-through. Can run $2,000 or more.'),
            ('Typical size', '40 to 60 or more cubic yards'),
            ('Time on site', '1 to 3 days for a full home'),
            ('Privacy', 'We keep your situation between us'),
        ],
        'sections': [
            sec('How a Hoarding Cleanup Works',
                ul('<strong>A private walk-through.</strong> We see the home, listen to what you need, and talk about what has to be saved. It is free, and there is no pressure to book.',
                   '<strong>A plan you agree to.</strong> We decide together which rooms come first, what the person wants to keep, and who makes the call on items we are not sure about.',
                   '<strong>A clear path.</strong> We open up doors, halls, and stairs first so everyone can move safely.',
                   '<strong>Room by room.</strong> We sort into keep, donate, recycle, and dispose. Anything on your list gets set aside.',
                   '<strong>Clean up.</strong> Once a room is empty we sweep it out. We can also do a deeper cleaning of kitchens and bathrooms.')),
            sec('What Does a Hoarder House Cleanout Cost?',
                p('A full hoarder home can run $2,000 or more. Most of the cost is volume. A house with every room filled often holds 40 to 60 cubic yards or more, and each of our full trailers holds 20. Stairs, narrow paths, and items that need careful sorting add time.'),
                p('If the whole house is more than you can do right now, start smaller. One room, the kitchen, or the garage can be done as its own job, priced by the load from $150 to $875.')),
            sec('Helping a Parent or Family Member Who Hoards',
                p('Families often want to clear everything while the person is away. It is understandable, but it can break trust and the clutter usually comes back. If your loved one is still living in the home, it tends to go better when they are part of it:'),
                ul('Talk about safety, such as blocked exits and fall risks, instead of mess.',
                   'Let them make decisions, even if it is slower.',
                   'Agree ahead of time on what will not be touched.',
                   'Start with a room that has fewer memories attached to it.',
                   'Consider involving a counselor who works with hoarding. We handle the hauling. They can help with the reasons behind it.')),
            sec('Things We Watch For',
                p('In very full homes, important items end up in unlikely places. Think envelopes, coat pockets, books, coffee cans, and purses. Give us a list of what may be in the house, like cash, jewelry, medication, firearms, titles, or family photos, and we will stop when we find them. For firearms, we will ask you to handle or secure them yourself.')),
            sec('When the Home Has Pests, Pet Damage, or Biohazards',
                p('Roaches, bed bugs, animal waste, and spoiled food do not scare us off. We remove infested furniture and mattresses, haul out contaminated belongings, and clean and sanitize what is left. We do not treat for pests, so plan for an exterminator, often once the clutter is out and they can reach the walls.'),
                p('On one recent job, animal feces and urine had soaked through the flooring. We removed the junk, tore out the floors in the hallway, bathroom, kitchen, and a bedroom, and then deep cleaned and sanitized the house. Photos are below.'),
                p('Biohazard, bed bug, and sanitizing work costs more than a regular cleanout because of the protection, disposal, and cleaning involved. If there is blood, sewage, or needles, tell us when you call so we can look at it first and tell you what it will take. We do not remove mold or asbestos.')),
            sec('Hoarder Cleanout or Estate Cleanout?',
                p('If the home is lived in and full of belongings in good order, our <a href="/estate-clean-out/">estate cleanout</a> page is a better fit. If rooms are blocked or the home is not safe to live in, you are in the right place. If only the garage is packed, start with a <a href="/garage-clean-out/">garage cleanout</a>.')),
        ],
        'faqs': [
            q('Will the neighbors know what is going on?', 'We do not discuss your job with anyone. If privacy is a worry, tell us and we will talk through parking and timing with you.'),
            q('Can we do the cleanout in stages?', 'Yes. Some families do one room at a time over several visits. We price each visit by the load.'),
            q('Do you work with adult children who live out of town?', 'Yes. We can meet a local relative, neighbor, or attorney at the home, and send photos and updates to you.'),
        ],
    },

    'property-manager-hub': {
        'facts': [
            ('Who we work with', 'Property managers, landlords, REO agents, HOAs, and commercial owners'),
            ('Scheduling', 'Same-day and next-day often available'),
            ('Billing', 'Invoices sent to your office'),
            ('Proof of work', 'Before and after photos'),
        ],
        'sections': [
            sec('The Order That Gets a Unit Rented Fastest',
                p('Most delays between tenants come from waiting on the next contractor. Here is how we can cover several of those steps in a row:'),
                ul('<strong>Clear it.</strong> Furniture, trash, and anything left in the garage, shed, or yard.',
                   '<strong>Tear out what is ruined.</strong> Carpet, flooring, cabinets, or a damaged vanity.',
                   '<strong>Your repairs and paint.</strong> Your maintenance team or contractor starts with an empty space.',
                   '<strong>Clean it.</strong> We come back for the final cleaning so it is ready to photograph and show.')),
            sec('Apartment Cleanouts and Bulk Trash',
                p('At apartment communities, the unit is only half of it. Couches and mattresses end up beside the dumpster at the end of every month, and the trash company will not touch them. We can clear the dumpster area once, or come on a schedule that matches your move-out dates. We also pick up overflow <a href="/bulk-cardboard-removal/">cardboard</a> and furniture left in breezeways.')),
            sec('Commercial Property Cleanup',
                p('We clean up the outside of retail and commercial properties as well. On recent jobs we have cleared trash and cardboard from around dumpsters and parking lots, raked litter out of drainage ditches, and hauled dumped furniture and bags out of the tree line behind a property. If you have had a warning from the city or a complaint from a tenant, send us the location and your deadline.')),
            sec('What It Costs',
                p('Hauling is priced by volume, from a $150 minimum to $875 for a full 20 cubic yard trailer, and you are only charged for the space used. In Sumner and Robertson Counties, loads are 10% less. Demolition runs about $1,300 for a half day and $2,600 for a full day, with taxes and fuel included. Cleaning is quoted by the unit. Full details are on our <a href="/pricing/">pricing page</a>.')),
            sec('How to Set Us Up as a Vendor',
                ul('Call 615-881-2505 or send a message with your company name and the areas you manage.',
                   'Tell us how you handle work orders, invoices, and approval limits.',
                   'Let us know if you need proof of insurance on file.',
                   'Send your first job. An address, access instructions, and a few photos are enough to get an estimate.')),
            sec('For Owners With One or Two Rentals',
                p('You do not need a large portfolio to call us. Many of our rental jobs come from people who own a single house and live an hour away. We can meet you, use a lockbox, or work with your neighbor, and send photos so you do not have to make the drive.')),
        ],
        'faqs': [
            q('Can you work from a lockbox or on-site manager?', 'Yes. Send us the access instructions with the job and we will let you know when we arrive and when we leave.'),
            q('Do you have a minimum number of units?', 'No. We take single jobs as well as regular work across several properties.'),
            q('What areas do you cover for property managers?', 'Middle Tennessee and Southern Kentucky, including Nashville, Sumner County, Robertson County, and Simpson County, KY.'),
        ],
    },

    'light-demolition': {
        'facts': [
            ('Price', 'About $1,300 half day, $2,600 full day, taxes and fuel included'),
            ('Crew', '3 to 4 people'),
            ('Included', 'Tear-out, loading, and debris haul-away'),
            ('We do not do', 'Electrical, plumbing, gas, or asbestos work'),
        ],
        'sections': [
            sec('Kitchen Demolition',
                p('We take out upper and lower cabinets, countertops, backsplash, flooring, and appliances. If the layout is changing, we can remove drywall down to the studs as well. Before we start, the water should be shut off, and any gas line or hardwired appliance needs to be disconnected by a licensed plumber or electrician.'),
                p('If you are saving something, such as the sink or a run of cabinets for the garage, tell us first and we will take it out carefully.')),
            sec('Bathroom Demolition and Subfloor Removal',
                p('Bathrooms are small but heavy. Cast iron tubs, mortar-set tile, and layers of old flooring add up. We remove tubs, showers, vanities, toilets, tile, and damaged drywall.'),
                p('Leaks around a toilet or tub often rot the floor underneath. We can cut out bad subfloor and leave the joists open so your contractor or plumber can see what they are working with. In one two-story condo, we removed the subfloor in the bathrooms, bedrooms, and hallway down to the floor trusses. Photos are below.')),
            sec('Removing Floors Ruined by Pet Urine',
                p('Urine gets under vinyl, laminate, and hardwood and soaks into the wood below, which is why the smell comes back after the surface is cleaned. We tear out the flooring and underlayment so you can see how far the damage goes, haul it away, and sanitize what stays. If the subfloor is too far gone, we can cut that out too. This work is priced higher than a regular floor tear-out.')),
            sec('Basement and Whole-Interior Tear-Outs',
                p('For larger projects, we strip out wall paneling, drywall, ceilings, carpet, flooring, and built-ins and leave the framing. That helps after water damage, before a full remodel, or when an investor wants the house opened up before planning the work. We need to know which walls are load-bearing. If nobody is sure, a contractor or engineer should check before any framing is removed.')),
            sec('Shed Removal, Decks, and Outdoor Structures',
                p('Outside, we take down sheds, decks, porches, playsets, gazebos, carports, and <a href="/fence-removal/">fences</a>. Sheds are emptied first if you need it, and the contents can go on the same trailer. We can also remove the blocks or skids underneath. If a <a href="/hot-tub-removal/">hot tub</a> is part of the deck, we handle both.')),
            sec('How Demolition Is Priced',
                p('Every project gets a free estimate, but these numbers will help you plan. A half day of about 4 hours runs around $1,300, and a full day of about 8 hours runs around $2,600. That includes a crew of 3 to 4, debris hauling, taxes, and fuel.'),
                ul('<strong>A half day</strong> often covers one bathroom, a small kitchen, or a typical shed.',
                   '<strong>A full day</strong> fits a larger kitchen, several rooms of flooring, or a deck and shed together.',
                   '<strong>What adds time:</strong> multiple layers of flooring, tile set in mortar, concrete, upper floors, and a long carry to the trailer.')),
            sec('Before Demolition Day',
                ul('<strong>Permits.</strong> Rules change from one city and county to the next. Your local codes office can tell you what is needed.',
                   '<strong>Asbestos and lead.</strong> Homes built before about 1980 may have asbestos in floor tile, ceilings, or insulation, and lead in old paint. Have suspect materials tested first. We do not remove asbestos.',
                   '<strong>Utilities.</strong> Have water, gas, and power shut off or capped in the work area by a licensed professional.',
                   '<strong>Belongings.</strong> Move what you want to keep out of the room and nearby halls. Demolition is dusty, even when we close off the area.')),
        ],
        'faqs': [
            q('Do you do full house demolition?', 'We have handled complete interior tear-outs, and we welcome calls about full teardowns. We will walk the property with you and talk through permits, utilities, and scope before giving you an estimate.'),
            q('Can you work with my contractor?', 'Yes. We often do the tear-out and hauling so the contractor can start on a clean, open space. We are happy to talk with them about what stays.'),
            q('Can I do the demolition and have you haul the debris?', 'Yes. Construction debris is $875 for up to 10 cubic yards and $150 for each additional yard. Pile it where we can reach it and send us a photo.'),
        ],
    },
}


def src(url, text):
    """Link to the official page a local fact came from."""
    return f'<a href="{url}" target="_blank" rel="noopener">{text}</a>'


DISCOUNT_PRICE = '$135 minimum, $787.50 full trailer, with your 10% off'
STANDARD_PRICE = '$150 minimum, $875 full trailer'


# City rules below were checked on official city and county pages in December
# 2026. Fees and hours change often, so they are left out or linked.
CITY_CONTENT = {

    'nashville': {
        'facts': [
            ('Load price', STANDARD_PRICE),
            ('Local office', '159 4th Ave North, Ste 236'),
            ('Works for', 'Houses, apartments, condos, and businesses'),
            ('Scheduling', 'Next-day is common, same-day when open'),
        ],
        'intro': [
            'Junk removal in Nashville comes with problems you do not have in a small town: third-floor walk-ups, tight alleys, no place to park, and condo rules about when you can use the elevator. We handle furniture, appliances, full property cleanouts, and demolition across Davidson County, and we plan for parking and access before we show up.',
            'You pay by volume, starting at $150. Our crew does the lifting, loading, and hauling, and the price is set before we start.',
        ],
        'sections': [
            sec('Nashville Bulk Pickup vs. Hiring a Junk Removal Company',
                p('Metro has its own bulky item collection, and if you own a house with a front curb it is worth checking first. It covers furniture, mattresses, and appliances. You request a pickup, get a start date, and leave the items at the curb.'),
                p('It does not fit every situation. According to ' + src('https://www.nashville.gov/departments/waste-services/convenience-centers/bulky-item-collection', 'Metro\'s bulky item rules') + ':'),
                ul('Crews do not go onto private property, which leaves out most apartment, condo, and townhome complexes, private roads, and gated communities',
                   'Businesses are not served',
                   'Items left from an eviction are not collected',
                   'Tires, drywall, roofing, glass, paint, concrete, and bagged items are not accepted',
                   'You have to get everything to the curb yourself'),
                p('That is where we help. We come inside, go up the stairs, and haul from complexes, offices, and rentals. We also take tires, paint, drywall, roofing, and concrete.')),
            sec('Apartment and Condo Cleanouts',
                p('If you live in a building with a loading dock or a freight elevator, book the elevator first and give us the time window. Let us know the floor, whether there is a gate code, and where a truck and trailer can park. If street parking is tight, we can bring items down first and load quickly.'),
                p('Leaving a rental? We can take the furniture you are not moving and do the <a href="/move-in-move-out-cleaning/">move-out cleaning</a> after it is empty.')),
            sec('Older Homes and Renovation Debris',
                p('Neighborhoods such as Germantown, Edgefield, Lockeland Springs, Edgehill, and Belmont-Hillsboro have some of the oldest homes in the city. Remodeling one often means plaster, layers of flooring, and cast iron tubs, all of it heavy. Davidson County has no commercial construction landfill open to independent haulers, so that debris has to be driven to another county. That is why heavy construction debris is priced separately, at $875 for up to 10 cubic yards.'),
                p('Metro requires a permit to demolish a building or structure, and many older neighborhoods have historic overlays with added rules. Call Metro Codes at 615-862-6550 before you schedule <a href="/light-demolition/">demolition</a>.')),
            sec('Taking It to a Nashville Convenience Center Yourself',
                p('If you have a truck and only a few things, Metro runs convenience centers at Anderson Lane, East, Ezell Pike, and Omohundro Place. You need to show a Davidson County address, commercial vehicles are not allowed, and you do your own unloading. Check ' + src('https://www.nashville.gov/departments/waste-services/convenience-centers', 'the current rules and fees') + ' before you load up, since each center accepts different items.')),
            sec('Property Cleanouts for Landlords, Realtors, and Businesses',
                p('We clear rentals, estates, foreclosures, offices, and retail spaces in Nashville, Antioch, Madison, Bellevue, Donelson, Hermitage, and the surrounding area. If you manage more than one property, see our <a href="/property-manager-hub/">property manager services</a>. For a family home, start with <a href="/estate-clean-out/">estate cleanouts</a>.')),
        ],
        'faqs': [
            q('Does Metro Nashville pick up furniture from apartments?', 'Metro bulky item collection does not go onto private property, which includes most apartment, condo, and townhome complexes. We pick up from inside your unit.'),
            q('Can you haul items left after an eviction in Nashville?', 'Yes. Metro does not collect eviction items. We clear the unit and the curb once you have legal possession.'),
            q('Do you pick up in downtown Nashville?', 'Yes. Tell us about parking, loading docks, and elevator times when you book so we can plan around them.'),
        ],
    },

    'hendersonville': {
        'facts': [
            ('Load price', DISCOUNT_PRICE),
            ('County', 'Sumner County, 10% off load prices'),
            ('We take', 'Whole-house cleanouts, move-out piles, and remodel debris'),
            ('Scheduling', 'Next-day is common, same-day when open'),
        ],
        'intro': [
            'Hendersonville homeowners tend to call us for the jobs that are too big for the curb: a garage that has filled up over twenty years, an old deck that needs to come down, or a parent\'s house that has to be emptied before it sells.',
            'We serve the whole city, including Indian Lake, Walton Ferry, Cages Bend, Rockland Road, and Old Town. As a Sumner County customer, you get 10% off our load prices.',
        ],
        'sections': [
            sec('What Hendersonville\'s Trash Pickup Will Not Take',
                p('Hendersonville has a good curbside program. Residents can set out two bulk items a week, so if you have one couch and can get it to the street, use it. ' + src('https://www.hvilletn.org/301/Bulk-Trash-Items', 'The city\'s bulk trash rules') + ' do rule out some common jobs:'),
                ul('Cleanouts and move-outs',
                   'Construction and remodeling material',
                   'Carpet and tires',
                   'Refrigerators and freezers that still have refrigerant in them',
                   'Sectionals and trampolines that have not been taken apart'),
                p('Most bulk items also have to be 50 pounds or less. That is where we come in. We carry items out of the house, take apart what needs it, and remove everything in one visit instead of two pieces a week.')),
            sec('Garage and Whole-House Cleanouts',
                p('Many Hendersonville homes are single-family houses on good-sized lots, with a garage, an attic, and often a shed. That is plenty of room to collect things. We can empty one space or work through the whole house. See how a <a href="/garage-clean-out/">garage cleanout</a> works, or read about <a href="/estate-clean-out/">estate cleanouts</a> if you are settling a family home.')),
            sec('Lake Homes, Decks, and Hot Tubs',
                p('Homes near Old Hickory Lake often have decks, sheds, and hot tubs that have seen a lot of weather. We cut up and haul away <a href="/hot-tub-removal/">hot tubs</a>, usually for $350 to $600, and take down <a href="/light-demolition/">decks, sheds, and old fences</a>. If the yard slopes toward the water, send photos so we can plan how to get everything out.'),
                p('Call Hendersonville Building & Codes at 615-822-3802 to ask whether your demolition project needs a permit.')),
            sec('Moving Out or Selling a Hendersonville Home',
                p('Closing dates do not wait for a two-item weekly pickup. If you are moving, call us once you know what is not going with you. We can clear the leftovers after the movers leave, then do the <a href="/move-in-move-out-cleaning/">move-out cleaning</a> so the house is empty and ready for the walk-through. Realtors can meet us at the home or leave a lockbox code.')),
            sec('Hauling It to the Dump Yourself',
                p('The nearest place to take a load is the ' + src('https://www.resourceauthorityinsumner.org/', 'Resource Authority in Sumner County') + ' at 625 Rappahannock Wire Road in Gallatin. It charges by weight and has separate fees for mattresses and tires. It does not take hazardous waste. If you do not have a truck, or the load would take several trips, compare the fees, fuel, and time with having us do it.')),
        ],
        'faqs': [
            q('Does the city of Hendersonville pick up furniture?', 'Yes, residents can set out up to two bulk items a week at the curb, with weight limits and some exclusions. The city does not collect cleanouts or move-outs. We do.'),
            q('Can you remove carpet and remodeling debris in Hendersonville?', 'Yes. The city does not collect either one at the curb. We can haul a pile you already have or do the tear-out as well.'),
            q('Do Hendersonville customers get a discount?', 'Yes. Hendersonville is in Sumner County, so load prices are 10% off. A minimum pickup is $135 instead of $150.'),
        ],
    },

    'gallatin': {
        'facts': [
            ('Load price', DISCOUNT_PRICE),
            ('County', 'Sumner County, 10% off load prices'),
            ('We take', 'Carpet, toilets, tires, and remodel debris'),
            ('Scheduling', 'Next-day is common, same-day when open'),
        ],
        'intro': [
            'We haul junk for homes, rentals, and businesses all over Gallatin, from older houses around the Square to newer neighborhoods near Fairvue and Foxland. If it is too big, too heavy, or too much for the monthly city pickup, we can usually get it out this week.',
            'Gallatin is in Sumner County, so you get 10% off our load prices. A minimum pickup is $135.',
        ],
        'sections': [
            sec('How Gallatin\'s Monthly Bulk Pickup Works',
                p('The city offers bulk pickup once a month for its trash customers. You have to get on the list ahead of time, and items cannot sit at the curb for more than five days before the pickup. It covers furniture, appliances, and scrap metal. Get the current dates from the ' + src('https://www.gallatintn.gov/417/Bulk-Pick-Up', 'city\'s bulk pickup page') + ' or call 615-452-2147.'),
                p('The city does not take remodeling debris, carpet, toilets, tires, auto parts, or concrete. If you have any of those, missed the sign-up, or cannot wait until next month, give us a call.')),
            sec('An Alternative to Renting a Dumpster in Gallatin',
                p('A lot of people start by looking for a dumpster. If you have a two-week project and want to load it yourself, renting one is a good choice, though we do not rent them. If the pile is ready to go now, junk removal is often easier. Nothing sits in your driveway, there is no rental period, and you do not lift anything. Our 20 cubic yard trailer leaves the same day it arrives, and you only pay for the part you fill.')),
            sec('Demolition and Remodel Debris',
                p('We tear out kitchens, bathrooms, flooring, and drywall, and take down sheds and decks. Gallatin has a demolition permit application that asks for an asbestos letter or report and proof that utilities are disconnected. Ask Building Codes at 615-451-5968 whether your project needs one.'),
                p('If your home is in the East Main Street or Woodson Terrace historic district, check with the city before removing any structure, because there is a separate approval process. Then see how our <a href="/light-demolition/">demolition service</a> is priced.')),
            sec('Estate, Eviction, and Rental Cleanouts',
                p('For families, we clear homes room by room and set aside what you want to keep. For landlords, we empty units so repairs can start. Read more about <a href="/estate-clean-out/">estate cleanouts</a> and <a href="/eviction-clean-out/">eviction cleanouts</a>. If you have copper, brass, or aluminum, we also <a href="/scrap-metal-pickup/">buy scrap metal</a> and can pick it up in Gallatin.')),
            sec('Where to Take Junk in Gallatin Yourself',
                p('The ' + src('https://www.resourceauthorityinsumner.org/', 'Resource Authority in Sumner County') + ' is right in town at 625 Rappahannock Wire Road. It takes household trash and construction debris by weight, and charges separately for mattresses and tires. It does not take hazardous waste. For one pickup load, doing it yourself may cost less. For a full garage, count the trips first.')),
        ],
        'faqs': [
            q('Will the city of Gallatin pick up carpet or remodeling debris?', 'No. Those are on the list of items the city does not take with bulk pickup. We haul both.'),
            q('Do you rent dumpsters in Gallatin?', 'No. We bring a 20 cubic yard trailer, load it for you, and take it away the same day.'),
            q('Do Gallatin customers get a discount?', 'Yes. Gallatin is in Sumner County, so load prices are 10% off.'),
        ],
    },

    'portland': {
        'facts': [
            ('Load price', DISCOUNT_PRICE),
            ('County', 'Sumner County, 10% off load prices'),
            ('We take', 'Barn, shed, and house cleanouts'),
            ('Our base', 'Next door in Orlinda, TN'),
        ],
        'intro': [
            'Portland is right in our backyard. Our crew and trailers are based in neighboring Orlinda, so house cleanouts, barn cleanouts, and single-item pickups in Portland are some of the easiest for us to schedule.',
            'We work in town and out in the county, including Mitchellville and the areas along the Kentucky line. Sumner County customers get 10% off load prices.',
        ],
        'sections': [
            sec('House, Barn, and Shed Cleanouts in Portland',
                p('Portland picks up large items by request inside the city limits. ' + src('https://cityofportlandtn.gov/239/Sanitation-Department', 'The Sanitation Department') + ' does not take cleanouts of homes, barns, or sheds, or items from a move-out. It also leaves remodeling debris, tires, roofing, and concrete.'),
                p('Those are the jobs we do most. Old barns and outbuildings around Portland can hold decades of lumber, tools, tires, fencing, and broken equipment. We sort out what you want to keep, load the rest, and separate the metal. If the building itself is ready to come down, ask about <a href="/light-demolition/">shed and structure removal</a>.')),
            sec('If You Live Outside the City Limits',
                p('City pickup and the city\'s convenience center are only for Portland residents. If you are out in the county, there is no curbside crew to call for a couch or an old freezer. We drive out to rural addresses all the time. Tell us about long gravel driveways, gates, or soft ground so we bring the right setup.')),
            sec('Rentals, Vacant Homes, and Evictions',
                p('Portland\'s sanitation rules do not cover vacant homes or evictions, and landlords and contractors cannot use the convenience center. If you own a rental here, we can clear it, haul everything, and <a href="/move-in-move-out-cleaning/">clean it</a> for the next tenant. See <a href="/eviction-clean-out/">eviction cleanouts</a> for how that works.')),
            sec('Do It Yourself: Portland\'s Convenience Center',
                p('City residents can take furniture, mattresses, appliances, and electronics to the ' + src('https://www.cityofportlandtn.gov/240/Convenience-Center', 'convenience center') + ' at 1137 Parkers Chapel Road. It is open only certain days and does not take household trash. For bigger loads, the Resource Authority in Sumner County is in Gallatin.')),
            sec('What a Portland Junk Pickup Costs',
                p('With the Sumner County discount, a minimum pickup of up to 2 cubic yards is $135, a quarter trailer is $238.50, a half trailer is $427.50, and a full 20 cubic yard trailer is $787.50. Loads in between are prorated. A barn or whole house can take more than one trailer, so we look at those in person first. Mattresses, tires, and heavy construction debris have their own prices, all listed on our <a href="/pricing/">pricing page</a>.')),
            sec('Permits for Tearing Down a Structure',
                p('Portland Building Codes issues demolition permits. Call 615-325-6776 with the size and location of your shed, barn, or house before the work is scheduled.')),
        ],
        'faqs': [
            q('Will the city of Portland clean out my barn or shed?', 'No. The city does not collect home, barn, or shed cleanouts. We do, both inside and outside the city limits.'),
            q('How far outside Portland do you go?', 'We cover all of the Portland area, including Mitchellville, Orlinda, and across the line into Franklin, KY.'),
            q('Do Portland customers get a discount?', 'Yes. Portland customers get 10% off load prices, so a minimum pickup is $135.'),
        ],
    },

    'springfield': {
        'facts': [
            ('Load price', DISCOUNT_PRICE),
            ('County', 'Robertson County, 10% off load prices'),
            ('We take', 'Mattresses, carpet, tires, and sheds'),
            ('Available', 'Year-round, not just April and October'),
        ],
        'intro': [
            'Springfield only collects bulky waste from the curb in April and October. The rest of the year, that couch or stack of old mattresses is up to you. We haul junk in Springfield all year, and we do the carrying.',
            'Our crew is based in Robertson County, in Orlinda. You get 10% off our load prices, with a minimum pickup of $135.',
        ],
        'sections': [
            sec('Springfield Bulky Waste Collection: What to Know',
                p('During April and October, city crews collect a limited number of bulky items from residents without a call. In other months, putting junk at the curb can lead to a fine, according to ' + src('https://www.springfieldtn.gov/204/Bulky-Waste-Collection', 'the city\'s bulky waste page') + '. Apartments, condos, and businesses are not included.'),
                p('Even in those two months, there is a long ' + src('https://www.springfieldtn.gov/409/What-Cannot-Be-Collected', 'list of what the city cannot collect') + ':'),
                ul('Mattresses and box springs',
                   'Tires',
                   'Carpet, lumber, and remodeling debris',
                   'Roofing and sheds',
                   'Toilets',
                   'Belongings from an eviction or a change of tenants'),
                p('We take all of those. Mattresses and box springs are $50 each when added to a load, and tires start at $15.')),
            sec('Rental and Eviction Cleanouts in Springfield',
                p('Since the city will not collect items after a tenant leaves, landlords need another plan. We empty the unit, clear the yard, and can tear out ruined flooring while we are there. Once you have possession, call us with the address. You can read more about <a href="/eviction-clean-out/">eviction cleanouts</a> and <a href="/property-manager-hub/">services for property managers</a>.')),
            sec('Older Homes, Full Attics, and Sheds',
                p('Springfield has a good share of older houses, especially around the Square. They often come with packed attics, basements with narrow stairs, and a shed that is past saving. We carry items down, take apart furniture that will not fit through the door, and <a href="/light-demolition/">remove sheds</a>. The city says demolition may need a permit, so call Codes at 615-382-2200 first.')),
            sec('Taking a Load to the Robertson County Transfer Station',
                p('If you have a truck, the ' + src('https://www.robertsoncountytn.gov/departments/solid_waste/transfer_station.php', 'county transfer station') + ' is at 2916 W. County Farm Road. It charges by weight, with extra fees for mattresses and appliances that contain refrigerant. The smaller county convenience centers in Greenbrier, Cedar Hill, Orlinda, and Cross Plains only take bagged household garbage, so do not drive a couch there.')),
            sec('Junk Removal, Not Weekly Trash Service',
                p('We are not a weekly trash company. We come when you need us, take everything you point to, and leave the space swept. That makes us a good fit for a <a href="/garage-clean-out/">garage cleanout</a>, a move, an <a href="/estate-clean-out/">estate</a>, or one big item you cannot lift.')),
        ],
        'faqs': [
            q('When does Springfield, TN pick up bulky trash?', 'The city collects bulky items in April and October only. We pick up year-round.'),
            q('Who takes old mattresses in Springfield?', 'The city does not collect mattresses or box springs. We do. A single mattress is a minimum pickup at $135 with your Robertson County discount, or $50 when added to a load.'),
            q('Do you serve the rest of Robertson County?', 'Yes, including Greenbrier, Cedar Hill, Cross Plains, Orlinda, Coopertown, and Adams, all with 10% off load prices.'),
        ],
    },

    'white-house': {
        'facts': [
            ('Load price', DISCOUNT_PRICE),
            ('County', 'Robertson and Sumner, both 10% off'),
            ('We take', 'Full cleanouts, electronics, and remodel debris'),
            ('Our base', 'Nearby in Orlinda, TN'),
        ],
        'intro': [
            'White House sits across the Robertson and Sumner County line, and it does not matter which side you live on. You get 10% off our load prices either way. Our crew is based nearby in Orlinda, so we are in White House often.',
            'We pick up single items, clear garages and whole houses, haul remodeling debris, and take down sheds and decks.',
        ],
        'sections': [
            sec('White House Bulk Pickup and When to Call Us Instead',
                p('The ' + src('https://www.whitehousetn.gov/288/Sanitation-Division', 'city\'s Sanitation Division') + ' picks up bulk items by request. It is first come, first served, and there is a charge. Electronics and hazardous waste are not accepted. For one item that is already at the curb, call them at 615-672-3654 and compare.'),
                p('We make more sense when:'),
                ul('Items are still inside, upstairs, or behind the house',
                   'You have a full garage or several rooms to clear',
                   'You need it gone by a certain day',
                   'You have TVs, computers, or other electronics',
                   'There is remodeling debris mixed in')),
            sec('Looking for a Dumpster Rental in White House?',
                p('We do not rent dumpsters, but we may be able to save you the trouble. With a dumpster, you find a place to put it, load it yourself, and pay for the whole container even if it is half full. With us, a crew loads a 20 cubic yard trailer for you and hauls it off the same day, and you only pay for the space you use. If your project will take several weeks, a dumpster is probably the better choice.')),
            sec('Moving In or Moving Out',
                p('White House has added a lot of new neighborhoods, including Summerlin, The Parks, Concord Springs, Dorris Farms, and Legacy Farms. New homes come with stacks of boxes and packaging, and old furniture that does not fit the new place. We do <a href="/bulk-cardboard-removal/">cardboard pickup</a>, <a href="/junk-removal/">furniture removal</a>, and <a href="/move-in-move-out-cleaning/">move-out cleaning</a> for the home you are leaving.')),
            sec('Sheds, Decks, Fences, and Hot Tubs',
                p('We take apart and haul off backyard structures, including <a href="/fence-removal/">fences</a> and <a href="/hot-tub-removal/">hot tubs</a>. Your HOA may have rules about when the work can be done. White House Planning and Codes, at 615-672-4350, can tell you if your <a href="/light-demolition/">demolition project</a> needs a permit.')),
            sec('Drop-Off Options Near White House',
                p('City sanitation customers get a limited number of drop-offs at Public Services, 725 Industrial Drive, and the city has held bulk drop-off days in the past. Ask the Sanitation Division for current dates. For larger loads, there is a Robertson County transfer station in Springfield and the Resource Authority in Gallatin.')),
        ],
        'faqs': [
            q('Is White House in the 10% discount area?', 'Yes. White House is in both Robertson and Sumner Counties, and both get 10% off load prices. A minimum pickup is $135.'),
            q('Do you rent dumpsters in White House, TN?', 'No. We bring a trailer, do the loading, and haul it away the same day.'),
            q('Can you pick up old TVs and computers?', 'Yes. The city does not take electronics with bulk pickup. We can add them to any load.'),
        ],
    },

    'goodlettsville': {
        'facts': [
            ('Load price', '$150 to $875. 10% off on the Sumner side.'),
            ('Counties', 'Davidson and Sumner'),
            ('We take', 'Carpet, lumber, tires, and remodel debris'),
            ('Scheduling', 'Next-day is common, same-day when open'),
        ],
        'intro': [
            'Goodlettsville is split between Davidson and Sumner Counties, and it has a bit of everything: established neighborhoods, townhomes, apartments, and shops along Dickerson Pike and Long Hollow Pike. We do junk removal, cleanouts, and demolition for all of them.',
            'If your address is on the Sumner County side, you get 10% off load prices. Tell us your address when you call and we will check.',
        ],
        'sections': [
            sec('City Bulk Pickup or Junk Removal: Which Costs Less?',
                p('Goodlettsville charges a set fee for each bulk item it picks up at the curb, and you pay before the pickup. If you have one or two pieces and can get them outside, the city is likely your cheapest option. You can request it on ' + src('https://www.goodlettsville.gov/707/Bulk-Rubbish-Woodwaste-Curbside-Collecti', 'the city\'s bulk collection page') + ' or at 615-851-2200.'),
                p('Once you have a room or a garage full, paying by the item adds up. Our price is based on the space your load fills, no matter how many pieces are in it. We also carry everything out, so you do not have to line the curb with furniture.')),
            sec('Contractor and Remodeling Debris',
                p('The city does not pick up waste from contractors, and its drop-off center does not take construction waste, carpet, lumber, roofing, or tires. We haul all of those. If the work has not started, we can do the <a href="/light-demolition/">tear-out</a> too. Goodlettsville lists structure demolition among its permits, so check with Codes at 615-851-3741 before a building comes down.')),
            sec('Townhomes, Apartments, and HOA Neighborhoods',
                p('Many Goodlettsville neighborhoods have an HOA, and most do not want a couch on the curb for a week. We load straight from your home to the trailer, so there is nothing left out. If your complex has limits on parking or work hours, let us know when you book.'),
                p('For managers, we clear units, dumpster areas, and storage rooms. See our <a href="/property-manager-hub/">property manager services</a>.')),
            sec('Business Cleanouts and Cardboard',
                p('For stores, offices, and warehouses, we remove shelving, desks, displays, pallets, and <a href="/bulk-cardboard-removal/">bulk cardboard</a>. We can come before you open or after you close if that keeps the work away from customers. We also <a href="/scrap-metal-pickup/">buy scrap copper, brass, and aluminum</a> from shops and contractors.')),
            sec('Using the City Drop-Off Center',
                p('Goodlettsville residents can use the ' + src('https://www.goodlettsville.gov/708/Convenience-Drop-off-Recycling-Center', 'convenience and recycling center') + ' at 218 Connell Street with ID. It is open two days a week and charges by the vehicle load. It accepts metal and electronics, which makes it a good choice for small amounts.')),
        ],
        'faqs': [
            q('Which part of Goodlettsville gets the discount?', 'Addresses in Sumner County get 10% off load prices. Addresses in Davidson County pay our standard prices.'),
            q('Can you take carpet and lumber in Goodlettsville?', 'Yes. The city drop-off center does not accept them, but we do.'),
            q('Do you clean out garages and storage units in Goodlettsville?', 'Yes. Most garages take 2 to 4 hours and most storage units take 1 to 3 hours.'),
        ],
    },

    'franklin-ky': {
        'facts': [
            ('Load price', STANDARD_PRICE),
            ('Travel fee', '$50 for Kentucky addresses'),
            ('County', 'Simpson County, Kentucky'),
            ('Our base', 'Just across the state line in Orlinda, TN'),
            ('We also serve', 'Warren, Allen, and Logan Counties'),
        ],
        'intro': [
            'Looking for junk removal in Franklin, Kentucky? Our base in Orlinda, TN is just over the state line, so Franklin is one of the closest towns we serve. We pick up furniture and appliances, clean out houses, barns, and garages, and tear down old sheds.',
            'We work all over Simpson County, including Gold City, Middleton, Prices Mill, Providence, and Salmons, and we also take jobs in Bowling Green.',
        ],
        'sections': [
            sec('Getting Rid of Large Items in Simpson County',
                p('Regular household trash is handled by a contracted hauler, and bulk pickup depends on your location. Call before you put a couch or mattress at the road so it does not sit there.'),
                p('If you have a truck, the ' + src('https://www.scottwaste.com/convenience-center', 'Simpson County Convenience Center') + ' is at 2416 Kenneth Utley Drive in Franklin. It is open part of the week and charges by the item for mattresses, couches, chairs, and appliances. For a few pieces, that is the cheapest way to go. For a houseful, or anything you cannot lift, we can load it all in one visit.')),
            sec('Farm, Barn, and Outbuilding Cleanouts',
                p('Barns and equipment sheds collect old lumber, wire, tires, broken tools, and furniture that was only supposed to be there for a season. We sort and load it, pull out the metal for recycling, and haul the rest. We can take used motor oil and old paint, but not fuel, pesticides, or other farm chemicals, so set those aside. If you have copper or aluminum, ask about <a href="/scrap-metal-pickup/">scrap metal pickup</a>.')),
            sec('Older and Historic Homes in Franklin',
                p('Franklin has several historic districts, including Downtown, Cedars, Harristown, and West Cedar Street. Clearing one of these homes often means steep stairs, narrow doors, and heavy old furniture. We take our time, protect the parts that are staying, and set aside anything that looks valuable or personal. Our <a href="/estate-clean-out/">estate cleanout</a> page covers what to expect.')),
            sec('Sheds, Decks, and Interior Demolition',
                p('We take down sheds, decks, and fences, and tear out kitchens, bathrooms, and flooring. Demolition is listed on the county\'s residential permit form, so call Planning and Zoning at 270-586-3356 before you start. A half day of <a href="/light-demolition/">demolition</a> runs about $1,300 and a full day about $2,600, with taxes, fuel, and hauling included.')),
            sec('Rental and Foreclosure Cleanouts',
                p('For landlords, realtors, and banks with property in Franklin or Bowling Green, we clear the house and yard and send before and after photos. If you live out of town, a lockbox code is all we need to get started. See <a href="/foreclosure-clean-out/">foreclosure cleanouts</a> and <a href="/eviction-clean-out/">eviction cleanouts</a>.')),
        ],
        'faqs': [
            q('Is this Franklin, Kentucky or Franklin, Tennessee?', 'This page is for Franklin, Kentucky, in Simpson County. We also take jobs in Franklin, Tennessee and the rest of Williamson County.'),
            q('Do you charge extra to come to Kentucky?', 'There is a $50 travel fee for Kentucky addresses. Other than that, Franklin, KY customers pay our normal prices, starting at $150 for a minimum pickup.'),
            q('Do you serve Bowling Green, KY?', 'Yes. We take jobs in Bowling Green and Warren County. Call 615-881-2505 with your address and what you need removed.'),
        ],
    },
}
